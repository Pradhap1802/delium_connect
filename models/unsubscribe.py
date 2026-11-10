import requests
import json

from odoo import api, fields, models
from odoo.addons.delium_connect.utils import logger, proboscis_mapper, dcove_mapper, get_envir, notify
from odoo.exceptions import ValidationError


def _client_notification(title, message, notif_type):
  return {
    'type': 'ir.actions.client',
    'tag': 'display_notification',
    'params': {
      'title': title,
      'message': message,
      'type': notif_type,
    }
  }


class Unsubscribe(models.Model):
  _name = "delium.unsubscribe"
  _description = "Unsubscribe module to stop subscription to Delium"

  external_client_id = fields.Char(string="external_client_id", required=True)
  phone_for_unsubscribe = fields.Char(string="Phone Number", required=True)
  unsubscribe_otp_input = fields.Char(string="OTP")
  unsubscribe_reason = fields.Char(string="Reason", required=True)
  status = fields.Char(default="subscribed")

  def fetch_subscription_details(self):
    subscription = self.env['delium.subscription'].sudo().search([], limit=1)
    if not subscription:
      notify(self.env, "danger", self.env._("Subscription details missing."), self.env._("No subscription to Delium is found."))
      return None, None, None
    return subscription.external_client_id, subscription.domain, subscription.api_token

  def notifs_from_response(self, res):
    if res.status_code == 200:
      notify(self.env, "success", self.env._("Unsubscription initiated."), res.json()['message'])
    else:
      logger.info("[delium.unsubscribe] [Create] Failed to initiate unsubscribe")
      notify(self.env, "danger", self.env._("Unsubscribing initiate failed."), res.json()['message'])

  @api.model_create_multi
  def create(self, vals_list):
    logger.info("[delium.unsubscribe] [Create] Running create method ...")

    external_client_id, domain, api_token = self.fetch_subscription_details()

    if len(vals_list) > 1 or self.sudo().search_count([]):
      notify(self.env, "danger", self.env._("Unsubscribe already initiated"), self.env._("Retry with the existing unsubscribe entry."))
      raise ValidationError(self.env._("Already initiated. Retry with the existing unsubscribe entry."))

    if not api_token:
      notify(self.env, "danger", self.env._("Subscription details missing."), self.env._("No valid subscription to unsubscribe from."))
      raise ValidationError(self.env._("No valid subscription to unsubscribe from."))

    for vals in vals_list:
      vals['external_client_id'] = external_client_id
      res = self.do_initiate_unsubscribe(api_token, vals)
      self.notifs_from_response(res)

    return super().create(vals_list)

  def initiate_unsubscribe(self):
    self.ensure_one()
    if self.sudo().search_count([('status', '=', 'unsubscribed')]):
      notify(self.env, "danger", self.env._("Already unsubscribed."), self.env._("Nothing to do."))
      return

    external_client_id, domain, api_token = self.fetch_subscription_details()
    if not api_token:
      return _client_notification(
        self.env._('Subscription details missing.'),
        self.env._('No API token found for the subscription. Please subscribe and verify your subscription for the API token first.'),
        'danger')

    res = self.do_initiate_unsubscribe(api_token)
    if res.status_code == 200:
      notify(self.env, "success", self.env._('OTP sent for unsubscribing'), res.json()['message'])
      self.status = "initiated"
    else:
      logger.info("[delium.unsubscribe] [UnsubscribeInitiate] Initiate unsubscribe failed.")
      return _client_notification(self.env._('Unsubscription request failed.'), res.json()['message'], 'danger')

  def do_initiate_unsubscribe(self, api_token, vals=None):
    if vals is None:
      vals = {}
    headers = {'Content-Type': 'application/json', 'X-DELIUM-API-TOKEN': api_token}
    phone_for_unsubscribe = vals.get('phone_for_unsubscribe', self.phone_for_unsubscribe)
    proboscis_host = proboscis_mapper[get_envir(self.env)]
    res = requests.post(f"{proboscis_host}/ext/ephemeral_client/initiate_demote/{phone_for_unsubscribe}", verify=False, headers=headers)
    return res

  def unsubscribe(self):
    self.ensure_one()
    if self.sudo().search_count([('status', '=', 'unsubscribed')]):
      notify(self.env, "danger", self.env._("Already unsubscribed."), self.env._("Nothing to do."))
      return

    external_client_id, domain, api_token = self.fetch_subscription_details()
    if not api_token:
      return _client_notification(
        self.env._('Subscription details missing.'),
        self.env._('No API token found for the subscription. Please subscribe and verify your subscription for the API token first.'),
        'danger')

    # Mark sync as disabled.
    headers = {'Content-Type': 'application/json', 'X-SYNC-TOKEN': api_token}
    dcove_host = dcove_mapper[get_envir(self.env)]
    sync_res = requests.post(f"{dcove_host}/sync_config/deregister", verify=False, headers=headers)
    if sync_res.status_code == 200:
      notify(self.env, "success", self.env._('Sync disable complete.'), self.env._('Marked sync as disabled.'))
    else:
      logger.info("[delium.unsubscribe] [Unsubscribe] Failed to mark sync as disabled.")
      notify(self.env, "danger", self.env._('Unsubscription failed.'), self.env._('Failed to mark sync as disabled'))

    # Deprovision in proboscis
    headers = {'Content-Type': 'application/json', 'X-DELIUM-API-TOKEN': api_token}
    phone_for_unsubscribe = self.phone_for_unsubscribe
    otp_for_demote = self.unsubscribe_otp_input
    proboscis_host = proboscis_mapper[get_envir(self.env)]
    body = {
      "reason": self.unsubscribe_reason
    }
    res = requests.post(f"{proboscis_host}/ext/ephemeral_client/demote/{phone_for_unsubscribe}/{otp_for_demote}", verify=False, data=json.dumps(body), headers=headers)

    if res.status_code == 200:
      # Delete the sync configs
      sync_configs = self.env["delium.sync"].search([])
      if sync_configs:
        sync_configs.unlink()
      # Delete the subscription details.
      subscription = self.env["delium.subscription"].search([])
      if subscription:
        subscription.unlink()
      self.status = "unsubscribed"
      return _client_notification(
        self.env._('Unsubscription completed.'),
        self.env._("Sorry to see you go. Please write to us about how we can improve the product to sales@delium.co."),
        'danger')

    logger.info("[delium.unsubscribe] [Unsubscribe] Unsubscribe failed.")
    return _client_notification(self.env._("Unsubscription failed from Delium's CRM."), res.json()['message'], 'danger')
