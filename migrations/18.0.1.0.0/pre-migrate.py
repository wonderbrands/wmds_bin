# -*- coding: utf-8 -*-
def migrate(cr, version):
    cr.execute("""
        UPDATE ir_model_data
        SET module = 'wmds_bin'
        WHERE module = 'wmds'
          AND (
            name IN (
              'model_bin_storage', 'model_bin_log',
              'access_bin_storage_manager', 'access_bin_log_manager',
              'action_bin_storage', 'action_bin_log',
              'bin_menu', 'bin_storage_location_menu', 'bin_log_submenu',
              'view_bin_storage_list', 'view_bin_storage_form', 'view_bin_log_form',
              'field_log_line__bin_log_id',
              'field_sale_order_ei__on_bin', 'field_sale_order_ei__bin_id',
              'field_stock_move__on_bin', 'field_stock_move__bin_id',
              'field_stock_picking__bin_id', 'field_stock_picking_batch__bin_id',
              'selection__bin_storage__state__available', 'selection__bin_storage__state__blocked'
            )
            OR name LIKE 'field_bin_storage__%%'
            OR name LIKE 'field_bin_log__%%'
          )
    """)
    cr.execute("""
        UPDATE ir_model_data
        SET module = 'wmds_bin'
        WHERE module = 'wmds_cone' AND name = 'field_sale_order_ei__bin_since'
    """)
