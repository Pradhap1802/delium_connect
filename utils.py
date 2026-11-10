import logging

logger = logging.getLogger(__name__)

proboscis_mapper = {
  'dev': 'https://qa.local:9090',
  'qa': 'https://proboscis.delium.dev/api',
  'prod': 'https://proboscis.delium.io/api'
}


dcove_mapper = {
  'dev': 'http://localhost:7777',
  'qa': 'https://dcove.delium.dev',
  'prod': 'https://dcove.delium.io'
}


def get_envir(env):
  """Return the configured Delium environment ('dev' when nothing is configured).

  :param env: an odoo.api.Environment
  """
  config = env['delium.environment'].sudo().search([], limit=1)
  return config.envir or 'dev'


def notify(env, notif_type, title, message):
  """Send a toast notification to the current user's web client.

  Notifications must be sent to a res.users record (sending to a res.partner is
  deprecated).
  """
  env.user._bus_send("simple_notification", {
    "type": notif_type,
    "title": title,
    "message": message,
    "sticky": False,
    "duration": 3000
  })
