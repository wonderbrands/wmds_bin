# -*- coding: utf-8 -*-
{
    'name': 'WMDs · Bin',
    'summary': 'Módulo de almacenamiento y operaciones en BIN para WMDs',
    'version': '18.0.1.0.0',
    'category': 'Inventory/Inventory',
    'author': 'Wonderbrands',
    'license': 'LGPL-3',
    'depends': ['wb_sale_wholesale_approval', 'wmds'],
    'data': [
        'security/ir.model.access.csv',
        'views/bin_views.xml',
    ],
    'application': False,
    'installable': True,
}
