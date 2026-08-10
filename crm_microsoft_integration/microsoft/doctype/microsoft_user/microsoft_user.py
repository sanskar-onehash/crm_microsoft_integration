# Copyright (c) 2025, OneHash and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from crm_microsoft_integration.microsoft.integration.user import user

SYNC_MS_USER_TIMEOUT = 25 * 60
SYNC_MS_USER_JOB_NAME = "sync_microsoft_users"
SYNC_MS_USER_PRGRESS_ID = "sync_microsoft_users_progress"


class MicrosoftUser(Document):
    pass


@frappe.whitelist()
def sync_ms_users():
    frappe.enqueue(
        _sync_ms_users,
        queue="default",
        timeout=SYNC_MS_USER_TIMEOUT,
        job_name=SYNC_MS_USER_JOB_NAME,
    )
    return {
        "status": "success",
        "msg": "Microsoft Users syncing started in background.",
        "track_on": SYNC_MS_USER_PRGRESS_ID,
    }


def _sync_ms_users():
    ms_users = user.get_users()
    total = len(ms_users)

    for idx, ms_user in enumerate(ms_users):
        frappe.publish_realtime(
            SYNC_MS_USER_PRGRESS_ID,
            {"progress": idx + 1, "total": total, "title": "Syncing Microsoft Users"},
        )
        microsoft_id = ms_user.get("id")
        principal_name = ms_user.get("principal_name")
        existing_user = frappe.db.exists("Microsoft User", {"id": microsoft_id})
        existing_principal = frappe.db.exists(
            "Microsoft User", {"principal_name": principal_name}
        )

        if not existing_user and existing_principal:
            frappe.rename_doc(
                "Microsoft User", existing_principal, microsoft_id, force=True
            )
            existing_user = microsoft_id
            existing_principal = microsoft_id

        if existing_user and existing_principal and existing_user != existing_principal:
            frappe.log_error(
                title="Microsoft user sync skipped conflicting user",
                message=(
                    f"Microsoft ID {microsoft_id} belongs to {existing_user}, but "
                    f"principal name {principal_name} belongs to {existing_principal}."
                ),
            )
            continue

        user_doc = None
        has_updated = False

        if existing_user:
            user_doc = frappe.get_doc("Microsoft User", existing_user)
            for fieldname, new_value in ms_user.items():
                old_value = user_doc.get(fieldname)

                if old_value != new_value:
                    user_doc.set(fieldname, new_value)
                    has_updated = True

            if has_updated:
                user_doc.save()
        else:
            has_updated = True
            user_doc = frappe.get_doc({"doctype": "Microsoft User", **ms_user})

        if not user_doc.user:
            existing_system_user = frappe.db.exists(
                "User", {"email": user_doc.mail or user_doc.principal_name}
            )
            if existing_system_user:
                user_doc.set("user", existing_system_user)
                has_updated = True

        if has_updated:
            user_doc.save()
    frappe.db.commit()
