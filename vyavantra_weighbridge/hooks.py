app_name = "vyavantra_weighbridge"
app_title = "Vyavantra Weighbridge"
app_publisher = "Vyavantra Tech Solution PVT. LTD"
app_description = "Weighbridge management and vehicle weight tracking system for Vyavantra."
app_email = "pratikrmane29@gmail.com"
app_license = "mit"

# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "vyavantra_weighbridge",
# 		"logo": "/assets/vyavantra_weighbridge/logo.png",
# 		"title": "Vyavantra Weighbridge",
# 		"route": "/vyavantra_weighbridge",
# 		"has_permission": "vyavantra_weighbridge.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# Bundles, not raw asset paths: the build writes a content-hashed filename, so a browser that cached
# the previous deploy is served the new file instead of its year-old copy (assets are sent immutable).
app_include_css = "weighbridge.bundle.css"
app_include_js = "weighbridge.bundle.js"

# include js, css files in header of web template
# web_include_css = "/assets/vyavantra_weighbridge/css/vyavantra_weighbridge.css"
# web_include_js = "/assets/vyavantra_weighbridge/js/vyavantra_weighbridge.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "vyavantra_weighbridge/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "vyavantra_weighbridge/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
jinja = {
	"methods": ["vyavantra_weighbridge.utils.marathi_number_words"],
}

# Installation
# ------------

# before_install = "vyavantra_weighbridge.install.before_install"
# after_install = "vyavantra_weighbridge.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "vyavantra_weighbridge.uninstall.before_uninstall"
# after_uninstall = "vyavantra_weighbridge.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "vyavantra_weighbridge.utils.before_app_install"
# after_app_install = "vyavantra_weighbridge.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "vyavantra_weighbridge.utils.before_app_uninstall"
# after_app_uninstall = "vyavantra_weighbridge.utils.after_app_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "vyavantra_weighbridge.notifications.get_notification_config"

# Awesome Bar
# -----------
# Extra search results: list of dicts with label, description, route, index.
# route: ["List", "ToDo"], "/desk/docs/some/page", or "https://example.com"
# awesomebar_search = ["vyavantra_weighbridge.search.awesomebar_results"]

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# DocType Class
# ---------------
# Override standard doctype classes

# override_doctype_class = {
# 	"ToDo": "custom_app.overrides.CustomToDo"
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# phone numbers: 10 digit Indian mobile, checked on every doctype that has a Phone field
doc_events = {
	dt: {"validate": "vyavantra_weighbridge.utils.validate_indian_mobile"}
	for dt in ("Cane Supplier", "Cane Agent", "Contractor Master", "Weighbridge Settings")
}
for _dt in ("Cane Supplier", "Contractor Master"):
	doc_events[_dt]["validate"] = [doc_events[_dt]["validate"], "vyavantra_weighbridge.utils.validate_ifsc"]
# names are stored with no outer spaces and one space between words (duplicates.TIDY_FIELDS)
from vyavantra_weighbridge.duplicates import TIDY_FIELDS as _TIDY_FIELDS

for _dt in _TIDY_FIELDS:
	doc_events.setdefault(_dt, {}).update({
		"before_insert": "vyavantra_weighbridge.duplicates.tidy_names",
		"before_validate": "vyavantra_weighbridge.duplicates.tidy_names",
	})
# the same bank account / Aadhaar number cannot be on two records (duplicates.UNIQUE_NUMBERS)
from vyavantra_weighbridge.duplicates import UNIQUE_NUMBERS as _UNIQUE_NUMBERS

for _dt in _UNIQUE_NUMBERS:
	_events = doc_events.setdefault(_dt, {})
	_hooks = _events.get("validate", [])
	_hooks = [_hooks] if isinstance(_hooks, str) else list(_hooks)
	_events["validate"] = _hooks + ["vyavantra_weighbridge.duplicates.check_unique_numbers"]
# no master name twice, whatever the spacing (duplicates.UNIQUE_NAMES)
from vyavantra_weighbridge.duplicates import UNIQUE_NAMES as _UNIQUE_NAMES

for _dt in _UNIQUE_NAMES:
	_events = doc_events.setdefault(_dt, {})
	_hooks = _events.get("validate", [])
	_hooks = [_hooks] if isinstance(_hooks, str) else list(_hooks)
	_events["validate"] = _hooks + ["vyavantra_weighbridge.duplicates.check_unique_name"]
# a renamed master carries its new name to the diesel entries that show it
for _dt in ("Contractor Master", "Tractor Number", "Petrol Pump"):
	doc_events.setdefault(_dt, {})["on_update"] = (
		"vyavantra_weighbridge.vyavantra_weighbridge.doctype.diesel_issue_entry.names.sync_from_master"
	)
# and a corrected vehicle number to the Brix entries as well
doc_events["Tractor Number"]["on_update"] = [
	doc_events["Tractor Number"]["on_update"],
	"vyavantra_weighbridge.vyavantra_weighbridge.doctype.brix_entry.brix_entry.sync_from_tractor",
]

# Row discount on invoices lowers the line Amount and leaves Qty and Rate as typed; the subclasses are
# the stock invoices with that one step added (vyavantra_weighbridge/line_discount.py).
override_doctype_class = {
	"Purchase Invoice": "vyavantra_weighbridge.line_discount.LineDiscountPurchaseInvoice",
	"Sales Invoice": "vyavantra_weighbridge.line_discount.LineDiscountSalesInvoice",
}

# logo size of the top bar comes from Weighbridge Settings
boot_session = "vyavantra_weighbridge.utils.boot_logo_size"

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"vyavantra_weighbridge.tasks.all"
# 	],
# 	"daily": [
# 		"vyavantra_weighbridge.tasks.daily"
# 	],
# 	"hourly": [
# 		"vyavantra_weighbridge.tasks.hourly"
# 	],
# 	"weekly": [
# 		"vyavantra_weighbridge.tasks.weekly"
# 	],
# 	"monthly": [
# 		"vyavantra_weighbridge.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "vyavantra_weighbridge.install.before_tests"

# Overriding Methods
# ------------------------------
#
# Link field search (every "Link" field's dropdown on every form goes through this one endpoint):
# our master data (Village Master, Cane Supplier, Contractor Master, ...) is stored in Marathi, so
# when the plain search finds nothing, we retry with the Marathi phonetic transliteration of what
# was typed (see api.marathi_search_link) — typing "sahaji" in English also finds "शहाजी".
override_whitelisted_methods = {
	"frappe.desk.search.search_link": "vyavantra_weighbridge.api.marathi_search_link",
	# the list view's name filter gets the same retry (the masters in api.MARATHI_LIST_FILTERS)
	"frappe.desk.reportview.get": "vyavantra_weighbridge.api.marathi_list_get",
	"frappe.desk.reportview.get_count": "vyavantra_weighbridge.api.marathi_list_count",
}
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "vyavantra_weighbridge.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["vyavantra_weighbridge.utils.before_request"]
# after_request = ["vyavantra_weighbridge.utils.after_request"]

# Job Events
# ----------
# before_job = ["vyavantra_weighbridge.utils.before_job"]
# after_job = ["vyavantra_weighbridge.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"vyavantra_weighbridge.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []

after_install = "vyavantra_weighbridge.setup.after_install"
after_migrate = "vyavantra_weighbridge.setup.after_migrate_setup"
