# -*- coding: utf-8 -*-
import base64
import json
from io import BytesIO

import qrcode

from odoo import api, fields, models


class BinCartStorage(models.Model):
    _name = "bin.storage"
    _description = "Bin Storage"

    name = fields.Char(string="Nombre de BIN", required=True)
    ei = fields.One2many("sale.order.ei", "bin_id", string="Paquetes en BIN")
    moves = fields.One2many("stock.move", "bin_id", string="Productos de Fulfillment en BIN")
    state = fields.Selection([
        ('available', 'Disponible'),
        ('blocked', 'Bloqueado')
    ], string="Estado", default='available')

    qr_code_structure = fields.Char(
        string='QR Code',
        compute='_compute_qr_code',
        store=False
    )

    qr_image = fields.Image(
        string='QR Code Image',
        compute='_compute_qr_code',
        store=False
    )

    carrier_id = fields.Many2one("carriers.list", string="Carrier")
    origin_doc = fields.Char(string="Documento Origen (Candado)")

    def action_block_bin(self):
        for record in self:
            record.state = 'blocked'

    def action_unblock_bin(self):
        for record in self:
            record.state = 'available'

    @api.depends('name')
    def _compute_qr_code(self):
        for record in self:
            record.qr_code_structure = json.dumps({"name": record.name})

            if not record.name:
                record.qr_image = False
                continue

            qr = qrcode.QRCode(
                version=1,
                error_correction=qrcode.constants.ERROR_CORRECT_L,
                box_size=10,
                border=4,
            )
            qr.add_data(record.qr_code_structure)
            qr.make(fit=True)

            img = qr.make_image(fill_color="black", back_color="white")
            buffer = BytesIO()
            img.save(buffer, format='PNG')
            record.qr_image = base64.b64encode(buffer.getvalue())


class BinLog(models.Model):
    _name = "bin.log"
    _description = "Bin Log"

    bin_id = fields.Many2one("bin.storage", string="BIN")
    line_ids = fields.One2many("log.line", "bin_log_id")


class LogLineBin(models.Model):
    _inherit = "log.line"

    bin_log_id = fields.Many2one("bin.log", string="BIN Log")


class BinStockMove(models.Model):
    _inherit = "stock.move"

    on_bin = fields.Boolean(string="En bin", default=False)
    bin_id = fields.Many2one("bin.storage", string="BIN Actual", tracking=True)

    @api.depends('on_bin')
    def _compute_wmds_state(self):
        return super()._compute_wmds_state()

    def _wmds_compute_logistics_state(self):
        state = super()._wmds_compute_logistics_state()
        if state == 'in_stock' and self.on_bin:
            return 'on_bin'
        return state

    def _wmds_get_staging_info(self):
        info = super()._wmds_get_staging_info()
        info.update({
            'on_bin': bool(self.on_bin),
            'bin_id': self.bin_id.id if self.bin_id else False,
            'bin_name': self.bin_id.name if self.bin_id else False,
        })
        return info

    def _wmds_clear_staging(self):
        super()._wmds_clear_staging()
        self.write({'on_bin': False, 'bin_id': False})

    def _wmds_apply_dispatch_qty(self, qty):
        super()._wmds_apply_dispatch_qty(qty)
        for move in self:
            if move.dispatched and (move.on_bin or move.bin_id):
                move.write({'on_bin': False})


class SaleOrderEIBin(models.Model):
    _inherit = "sale.order.ei"

    on_bin = fields.Boolean(string="En bin", default=False)
    bin_id = fields.Many2one("bin.storage", string="BIN Actual", tracking=True)
    bin_since = fields.Datetime(
        string='En BIN desde',
        copy=False,
        help='Momento en que la EI entró a un BIN. Base de la sugerencia de pasar a cono tras 1 hora.',
    )

    def _wmds_get_staging_info(self):
        info = super()._wmds_get_staging_info()
        info.update({
            'on_bin': bool(self.on_bin),
            'bin_id': self.bin_id.id if self.bin_id else False,
            'bin_name': self.bin_id.name if self.bin_id else False,
        })
        return info

    def _wmds_clear_staging(self, reason=False):
        super()._wmds_clear_staging(reason=reason)
        to_clear = self.filtered(lambda t: t.on_bin or t.bin_id)
        if to_clear:
            to_clear.write({'on_bin': False, 'bin_id': False, 'bin_since': False})


class StockPickingBin(models.Model):
    _inherit = 'stock.picking'

    bin_id = fields.Many2one('bin.storage', string='BIN')

    def _wmds_assign_bin(self, bin_record):
        now = fields.Datetime.now()
        for picking in self:
            picking.bin_id = bin_record.id
            picking.move_ids._wmds_clear_staging()
            picking.move_ids.write({'bin_id': bin_record.id, 'on_bin': True})
            if picking.sale_id:
                ei_tags = self.env['sale.order.ei'].sudo().search([
                    ('so_id', '=', picking.sale_id.id),
                    ('dispatched', '=', False)
                ])
                ei_tags._wmds_clear_staging()
                ei_tags.write({'bin_id': bin_record.id, 'on_bin': True, 'bin_since': now})

    def write(self, vals):
        if 'bin_id' in vals:
            for record in self:
                new_bin_id = vals.get('bin_id')
                if new_bin_id:
                    bin_record = self.env['bin.storage'].sudo().browse(new_bin_id)
                    record.move_ids.write({'bin_id': new_bin_id, 'on_bin': True})
                    self.env['wmds.log'].sudo().create({
                        'pick': record.id,
                        'log': f"BIN asignado manualmente: {bin_record.name}",
                        'user': self.env.user.id,
                    })
        res = super().write(vals)
        if 'bin_id' in vals:
            for record in self:
                record._eval_wmds_status()
        return res


class StockPickingBatchBin(models.Model):
    _inherit = 'stock.picking.batch'

    bin_id = fields.Many2one('bin.storage', string='BIN')

    def _wmds_assign_bin(self, bin_record):
        now = fields.Datetime.now()
        for batch_record in self:
            batch_record.bin_id = bin_record.id
            moves = batch_record.picking_ids.mapped('move_ids')
            moves._wmds_clear_staging()
            moves.write({'bin_id': bin_record.id, 'on_bin': True})
            so_ids = batch_record.picking_ids.mapped('sale_id.id')
            if so_ids:
                ei_tags = self.env['sale.order.ei'].sudo().search([
                    ('so_id', 'in', so_ids),
                    ('dispatched', '=', False)
                ])
                ei_tags._wmds_clear_staging()
                ei_tags.write({'bin_id': bin_record.id, 'on_bin': True, 'bin_since': now})

    def write(self, vals):
        if 'bin_id' in vals:
            for record in self:
                new_bin_id = vals.get('bin_id')
                if new_bin_id:
                    bin_record = self.env['bin.storage'].sudo().browse(new_bin_id)
                    record.picking_ids.write({'bin_id': new_bin_id})
                    record.picking_ids.mapped('move_ids').write({
                        'bin_id': new_bin_id,
                        'on_bin': True
                    })
                    self.env['wmds.log'].sudo().create({
                        'batch_pick': record.id,
                        'log': f"BIN asignado manualmente al lote: {bin_record.name}",
                        'user': self.env.user.id,
                    })
        return super().write(vals)


class SaleOrderBin(models.Model):
    _inherit = 'sale.order'

    def _wmds_release_staging_on_cancel(self):
        super()._wmds_release_staging_on_cancel()
        for record in self:
            ei_tags = self.env['sale.order.ei'].sudo().search([
                ('so_id', '=', record.id),
                ('on_bin', '=', True),
            ])
            bins_to_check = self.env['bin.storage']
            for tag in ei_tags:
                loc_info = f"BIN {tag.bin_id.name}" if tag.bin_id else "BIN"
                if tag.bin_id:
                    bins_to_check |= tag.bin_id
                tag.write({'on_bin': False, 'bin_id': False, 'bin_since': False})
                self.env['wmds.log'].sudo().create({
                    'sale': record.id,
                    'log': f"Paquete {tag.display_name_custom} removido automáticamente de {loc_info} por cancelación.",
                    'user': self.env.user.id,
                })
            for bin_record in bins_to_check:
                has_remaining = (
                    self.env["sale.order.ei"].sudo().search_count([('bin_id', '=', bin_record.id), ('on_bin', '=', True)]) > 0
                    or self.env["stock.move"].sudo().search_count([('bin_id', '=', bin_record.id), ('on_bin', '=', True)]) > 0
                )
                if not has_remaining:
                    bin_record.write({'state': 'available', 'carrier_id': False})
