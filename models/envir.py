from odoo import api, fields, models
from odoo.addons.delium_connect.utils import logger, notify
from odoo.exceptions import ValidationError


class DeliumEnvironment(models.Model):
  _name = "delium.environment"
  _description = "Config to switch between environments to Delium's infra"

  envir = fields.Selection(string="Envir", required=True, default="dev", selection=[('dev', 'Development'), ('qa', 'Quality Assurance'), ('prod', 'Production')])

  @api.model_create_multi
  def create(self, vals_list):
    logger.info("[delium.environemnt] [Create] Running create method ...")

    if len(vals_list) > 1 or self.sudo().search_count([]):
      notify(self.env, "danger", self.env._("Environment config already exists."), self.env._("You can have only one environment config."))
      raise ValidationError(self.env._("You can have only one config for the environment."))
    return super().create(vals_list)
