import requests
import json

from odoo import api, fields, models
from odoo.addons.delium_connect.utils import logger, proboscis_mapper, get_envir, notify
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


class Subscription(models.Model):
  _name = "delium.subscription"
  _description = "Subscribe to Delium's The Miner"

  # default fields. not to be shown on form
  licensed_products = fields.Char(string="Licensed Products", required=True, default='The Eye', readonly=True)
  vendor_name = fields.Char(string="Vendor Name", required=True, default='odoo', readonly=True)
  product_name = fields.Char(string="Product Name", required=True, default='odoo', readonly=True)
  use_internal_auth = fields.Boolean(string="Use Internal Auth", default=True, readonly=True)


  # Filled on response
  domain = fields.Char(string="Domain", readonly=True)
  api_token = fields.Char(string="Api Token", readonly=True)
  otp_validated = fields.Boolean(string="Otp Validated", default=False, readonly=True)
  otp_input = fields.Char(string="OTP: ")

  external_client_id = fields.Char(string="External Client Id", required=True)
  name = fields.Char(string="Name", required=True)
  vertical = fields.Selection(string="Vertical", required=True, selection=[('CPG', 'CPG'), ('CDIT', 'CDIT')], default='CPG')
  country = fields.Selection(string="Country", required=True, selection=[('INDIA', 'INDIA')], default='INDIA')
  user_name = fields.Char(string="User Name", required=True)
  user_phone = fields.Char(string="User Phone", required=True)
  user_email = fields.Char(string="User Email", required=True)
  billing_address = fields.Char(string="Billing Address", required=True)
  billing_number = fields.Char(string="Billing Number", required=True)
  billing_email = fields.Char(string="Billing Email", required=True)
  tax_name = fields.Selection(string="Tax Name", required=True, selection=[('GST_L', 'GST_L'), ('GST_R', 'GST_R')], default='GST_L')
  gst_no = fields.Char(string="Gst No", required=True)
  temp_token = fields.Char(string="Temp Token")


  def prepare_request_body(self, vals=None):
    if vals is None:
      vals = {}
    logger.info("======================")
    logger.info(f"Vals: {vals}")
    logger.info("======================")
    body = {
      "name": vals.get('name', self.name),
      "country": vals.get('country', self.country).upper(),
      "licensedProducts": [vals.get('licensed_products', self.licensed_products)],
      "productName": vals.get('product_name', self.product_name),
      "vendorName": vals.get('vendor_name', self.vendor_name),
      "vertical": vals.get('vertical', self.vertical).lower(),
      "useInternalAuth": vals.get('use_internal_auth', self.use_internal_auth),
      "userName": vals.get('user_name', self.user_name),
      "userPhone": vals.get('user_phone', self.user_phone),
      "userEmail": vals.get('user_email', self.user_email),
      "externalClientId": f"odoo{vals.get('external_client_id', self.external_client_id)}",
      "countryCode": vals.get('country', self.country)[:2].upper(),
      "licensingStores": ["*"],
      "billingAddress": vals.get('billing_address', self.billing_address),
      "billingNumber": vals.get('billing_number', self.billing_number),
      "billingEmail": vals.get('billing_email', self.billing_email),
      "taxName": vals.get('tax_name', self.tax_name),
      "gstNo": vals.get('gst_no', self.gst_no)
    }
    temp_token_used = vals.get('temp_token', self.temp_token)
    # temp_token is an unset Char (False) when the user did not provide one.
    if temp_token_used:
      body['tempToken'] = temp_token_used
    logger.info(f"Body: {body}")
    return body

  def fetch_subscription_details(self):
    subscription = self.sudo().search([], limit=1)
    if not subscription:
      notify(self.env, "danger", self.env._("Subscription details missing."),
             self.env._("No subscription to Delium is found. You must first subscribe and verify it for configuring the sync."))
      return None, None, None
    return subscription.external_client_id, subscription.domain, subscription.api_token

  def subscribe(self, vals=None):
    request_body = self.prepare_request_body(vals)
    headers = {'Content-Type': 'application/json'}
    proboscis_host = proboscis_mapper[get_envir(self.env)]
    res = requests.post(f"{proboscis_host}/ext/ephemeral_client/create", verify=False, data=json.dumps(request_body), headers=headers)
    return res

  def _apply_subscribe_response(self, res, vals):
    """Notify the user about the outcome of a subscribe call and fold the
    response into ``vals`` (the values about to be stored)."""
    if res.status_code == 200:
      response_body = res.json()
      if response_body.get('tempTokenUsed', False):
        notify(self.env, "success", self.env._("Subscription details fetched and saved"), response_body['message'])
        vals['api_token'] = response_body['apiToken']
        vals['domain'] = response_body['domain']
        vals['otp_validated'] = True
      else:
        notify(self.env, "success", self.env._("Subscription request recorded. Verification Pending"), response_body['message'])
        vals['domain'] = response_body['domain']
        vals['otp_validated'] = False
    else:
      logger.info("[delium.subscription] Subscribing to The Miner failed.")
      notify(self.env, "danger", self.env._("Subscription request failed."), res.json()['message'])
    return vals

  @api.model_create_multi
  def create(self, vals_list):
    logger.info("[delium.subscription] [Create] Running create method ...")

    if len(vals_list) > 1 or self.sudo().search_count([]):
      notify(self.env, "danger", self.env._("Subscription already exists."), self.env._("You can have only one subscription to the Miner."))
      raise ValidationError(self.env._("Subscription already exists. You can have only one subscription to the Miner."))

    for vals in vals_list:
      # Set defaults
      vals['licensed_products'] = 'The Eye'
      vals['vendor_name'] = 'odoo'
      vals['product_name'] = 'odoo'
      vals['use_internal_auth'] = True

      res = self.subscribe(vals)
      self._apply_subscribe_response(res, vals)

    return super().create(vals_list)

  def write(self, vals):
    logger.info("[delium.subscription] [Write] Running write method... ")
    self.ensure_one()

    # Do not allow any changes if api token or domain exists.
    if self.api_token:
      logger.info("[delium.subscription] [Write] API token already exists. No more operations performed on subscription.")
      notify(self.env, "danger", self.env._("Subscription complete and verified."),
             self.env._("Your subscription details are saved and verified. Edits are not allowed. Contact support to perform any changes."))
      return True

    if self.domain:
      if vals.get('external_client_id', self.external_client_id) != self.external_client_id:
        logger.info("[delium.subscription] [Write] Already subscribed with a different external client ID. Only one subscription is allowed")
        notify(self.env, "danger", self.env._("Already subscribed."),
               self.env._("Already subscribed with a different external client ID. Only one subscription is allowed"))
        return True
      vals['external_client_id'] = self.external_client_id
      logger.info("[delium.subscription] [Write] Already subscribed and domain exists in DB. Exiting the write method...")
      return super().write(vals)

    res = self.subscribe(vals)
    self._apply_subscribe_response(res, vals)
    return super().write(vals)

  def resend_otp(self):
    logger.info("[delium.subscription] [Resend OTP] Resending OTP ...")
    self.ensure_one()
    if self.api_token:
      return _client_notification(self.env._('Already verified'), self.env._("Your verification is already complete."), 'danger')

    if not self.domain:
      return _client_notification(
        self.env._('Cannot Send OTP'),
        self.env._('OTP for verification can be sent only after subscribing. Save the subscription details to begin the verification.'),
        'danger')

    proboscis_host = proboscis_mapper[get_envir(self.env)]
    res = requests.post(f"{proboscis_host}/ext/ephemeral_client/{self.domain}/{self.user_phone}/resend_otp", verify=False)
    if res.status_code == 200:
      return _client_notification(
        self.env._('OTP Sent to your email %s', self.user_email),
        self.env._('Please check your email for the OTP'),
        'success')

    response_body = res.json()
    title = response_body['message'] if response_body['resend_in'] else self.env._("Failed to send OTP.")
    message = response_body['resend_in'] if response_body['resend_in'] else response_body['message']
    return _client_notification(title, message, 'danger')

  def verify_otp(self):
    logger.info("[delium.subscription] [Verify OTP] Verifying OTP ...")
    self.ensure_one()
    if self.api_token:
      return _client_notification(self.env._('Already verified'), self.env._("Your verification is already complete."), 'danger')

    if not self.domain:
      return _client_notification(
        self.env._('Cannot Verify OTP'),
        self.env._('OTP verification can be done only after subscribing. Save the subscription details to begin the verification.'),
        'danger')

    request_body = self.prepare_request_body()
    headers = {'Content-Type': 'application/json'}
    proboscis_host = proboscis_mapper[get_envir(self.env)]
    res = requests.post(f"{proboscis_host}/ext/ephemeral_client/{self.domain}/{self.user_phone}/{self.otp_input}", verify=False, data=json.dumps(request_body), headers=headers)
    if res.status_code == 200:
      response_body = res.json()
      # Call the ORM write directly: the overridden write() blocks/re-subscribes.
      super().write({'api_token': response_body['apiToken'], 'otp_validated': True})

      unsubscribe_entry = self.env["delium.unsubscribe"].search([])
      if unsubscribe_entry:
        unsubscribe_entry.unlink()
      return _client_notification(
        self.env._('OTP verification passed'),
        self.env._("Congratulations! Your subscription has been verified. You can now register for a sync."),
        'success')

    return _client_notification(self.env._('OTP verification failed'), res.json()['message'], 'danger')

  def resubscribe(self):
    logger.info("[delium.subscription] [Resubscribe] Resubscribing ...")
    self.ensure_one()

    if self.api_token:
      logger.info("[Resubscribe] API token already exists. No more operations allowed on subscription.")
      notify(self.env, "info", self.env._("No more edits allowed"),
             self.env._("Your subscription details are saved and verified. Contact support to perform any more changes."))
      return

    if self.domain:
      logger.info("[delium.subscription] [Resubscribe] Subscription already exists.")
      notify(self.env, "info", self.env._("Already subscribed. Verification Pending"),
             self.env._("You have already subscribed. Verification is pending. Use the Resend OTP button to generate a new OTP."))
      return

    res = self.subscribe()
    if res.status_code != 200:
      logger.info("[delium.subscription] [Resubscribe] Subscribing to The Miner failed.")
      return _client_notification(self.env._('Subscription request failed.'), res.json()['message'], 'danger')

    new_vals = self._apply_subscribe_response(res, {})
    # Call the ORM write directly: the overridden write() would subscribe again.
    super().write(new_vals)

  def generate_temp_token(self):
    logger.info("[delium.subscription] [Gen Temp Token] Generating Temp Token ...")
    self.ensure_one()

    if self.domain:
      logger.info("[delium.subscription] [Gen Temp Token] Subscription already exists.")
      notify(self.env, "info", self.env._("Already subscribed."), self.env._("You have already subscribed. No need to generate a temp token"))
      return

    request_body = self.prepare_request_body()
    headers = {'Content-Type': 'application/json'}
    proboscis_host = proboscis_mapper[get_envir(self.env)]
    res = requests.post(f"{proboscis_host}/ext/ephemeral_client/generate_temp_token", verify=False, data=json.dumps(request_body), headers=headers)

    if res.status_code == 200:
      return _client_notification(self.env._('Temp Token Generated'), res.json()['message'], 'success')

    logger.info("[delium.subscription] [Gen Temp Token] Generating temp token failed.")
    return _client_notification(self.env._('Temp Token generation failed.'), res.json()['message'], 'danger')
