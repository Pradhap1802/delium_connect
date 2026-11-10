{
  "name": "Delium Connect",
  "author": "DeliumTech",
  'summary': 'Integration app to allow syncing of data from Odoo to Delium.',
  'description': 'Integration app to allow syncing of data from Odoo to Delium.',
  'category': 'Inventory/Integrations',
  'images': [
    'static/images/banner.png',
  ],
  'application': True,
  'installable': True,
  "version": "20.0.1.0.0",
  'depends': ['base', 'bus', 'stock'],
  'website': 'https://www.delium.ai',
  'license': 'LGPL-3',
  "data": [
    "security/ir.access.csv",
    "views/unsubscribe.xml",
    "views/subscribe.xml",
    "views/sync.xml",
    "views/env.xml",
    "views/main_menu.xml"
  ]
}
