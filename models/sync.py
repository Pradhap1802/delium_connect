import requests
import json

from odoo import api, fields, models
from odoo.addons.delium_connect.utils import logger, dcove_mapper, get_envir, notify
from odoo.exceptions import ValidationError


class Sync(models.Model):
  _name = "delium.sync"
  _description = "Sync module to sync data to Delium"

  odoo_host = fields.Char(string="Odoo Host", required=True)
  sync_token = fields.Char(string="Sync Token Given by the Delium team for integration", required=True)
  database_pass = fields.Char(string="Api Key from odoo", required=True)
  database_user = fields.Char(string="Database User", required=True)
  database_name = fields.Char(string="Database name", required=True)
  store_ids = fields.Many2many('stock.warehouse', 'odoo_sync_stores_rel', 'config_id', 'warehouse_id', string="Stores to Sync", required=True)
  allow_sync = fields.Boolean(string="Allow Sync", required=True, default=True)

  def fetch_subscription_details(self):
    subscription = self.env['delium.subscription'].sudo().search([], limit=1)
    if not subscription:
      notify(self.env, "danger", self.env._("Subscription details missing."),
             self.env._("No subscription to Delium is found. You must first subscribe and verify it for configuring the sync."))
      return None, None, None
    return subscription.external_client_id, subscription.domain, subscription.api_token

  def register_to_sync(self, api_token, vals=None):
    if vals is None:
      vals = {}
    stores = [str(store_id) for store_id in self.sudo().search([]).store_ids.ids]
    request_body = {
      'provider': 'odoo.xml_rpc_connect',
      'odoo_url': vals.get('odoo_host', self.odoo_host),
      'db_name': vals.get('database_name', self.database_name),
      'apikey': vals.get('database_pass', self.database_pass),
      'db_user': vals.get('database_user', self.database_user),
      'stores': json.dumps(stores),
      'allow_sync': vals.get('allow_sync', self.allow_sync)
    }

    headers = {'Content-Type': 'application/json', 'X-SYNC-TOKEN': vals.get('sync_token', api_token)}
    dcove_host = dcove_mapper[get_envir(self.env)]
    res = requests.post(f"{dcove_host}/sync_config/register", verify=False, data=json.dumps(request_body), headers=headers)

    return res, api_token

  def read(self, fields=None, load='_classic_read'):
    records = super().read(fields, load)
    for res in records:
      if 'database_pass' in res:
        res['database_pass'] = '*********' if res['database_pass'] is not False else ''
      if 'sync_token' in res:
        res['sync_token'] = '*********'
    return records

  @api.model_create_multi
  def create(self, vals_list):
    logger.info("[delium.sync] [Create] Running create...")

    if len(vals_list) > 1 or self.sudo().search_count([]):
      notify(self.env, "danger", self.env._("Subscription already exists."), self.env._("You can have only one sync config."))
      raise ValidationError(self.env._("Sync config already exists. You can have only one sync config for the Miner."))

    external_client_id, domain, api_token = self.fetch_subscription_details()
    if not api_token:
      notify(self.env, "danger", self.env._("Subscription details missing."),
             self.env._("No API token found for the subscription. Please subscribe and verify your subscription for the API token first."))
      raise ValidationError(self.env._("No API token found for the subscription. Please subscribe and verify your subscription for the API token."))

    for vals in vals_list:
      vals['sync_token'] = api_token
      res, _api_token_used = self.register_to_sync(api_token, vals)
      self.notifs_from_response(res)

    return super().create(vals_list)

  def notifs_from_response(self, res):
    if res.status_code == 200:
      notify(self.env, "success", self.env._("Sync is registered."), res.json()['message'])
    else:
      logger.info("[delium.sync] [Create] Failed to save the sync config")
      notify(self.env, "danger", self.env._("Sync config update failed."), res.json()['message'])

  def write(self, vals):
    logger.info("[delium.sync] [Write] Running write...")
    self.ensure_one()

    external_client_id, domain, api_token = self.fetch_subscription_details()
    if not api_token:
      notify(self.env, "danger", self.env._("Subscription details missing."),
             self.env._("No API token found for the subscription. Please subscribe and verify your subscription for the API token first."))
    else:
      vals['sync_token'] = api_token
      res, _api_token_used = self.register_to_sync(api_token, vals)
      self.notifs_from_response(res)

    return super().write(vals)

  def update_sync_config(self):
    logger.info("[delium.sync] [Update Sync Config] Updating ...")
    self.ensure_one()
    external_client_id, domain, api_token = self.fetch_subscription_details()
    if not api_token:
      notify(self.env, "danger", self.env._("Subscription details missing."),
             self.env._("No API token found for the subscription. Please subscribe and verify your subscription for the API token first."))
      return
    response, sync_token_used = self.register_to_sync(api_token)
    if response.status_code == 200:
      # Call the ORM write directly: assigning the field would go through the
      # overridden write() and register the sync a second time.
      super().write({'sync_token': api_token})
