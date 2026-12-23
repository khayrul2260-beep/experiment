from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from .models import *
from experiment1.models import *
from django.contrib.auth import get_user_model
from .pagination import paginate_queryset


User = get_user_model()


def customers_page(request):

    # =========================================================
    # REGISTERED CUSTOMERS
    # =========================================================

    registered_customers = (
        User.objects
        .filter(is_staff=False)
        .prefetch_related(
            "orders__items"
        )
        .order_by("-last_login", "-date_joined")
    )


    registered_customer_data = []

    for customer in registered_customers:

        customer_orders = list(
            customer.orders.all()
        )

        valid_orders = [
            order
            for order in customer_orders
            if order.status != "Cancelled"
        ]

        total_orders = len(valid_orders)

        total_items = sum(
            item.quantity
            for order in valid_orders
            for item in order.items.all()
        )

        total_spent = sum(
            order.total_amount
            for order in valid_orders
            if order.status == "Delivered"
        )

        last_order = max(
            customer_orders,
            key=lambda order: order.created_at,
            default=None
        )


        # -----------------------------------------------------
        # LOGIN TIME
        #
        # Registered customer:
        # last_login is the primary sorting value.
        #
        # If the customer has never logged in,
        # date_joined is used as fallback.
        # -----------------------------------------------------

        last_login = (
            customer.last_login
            or customer.date_joined
        )


        registered_customer_data.append({

            "id": customer.id,

            "name": (
                customer.get_full_name()
                or customer.username
            ),

            "username": customer.username,

            "email": customer.email,

            "phone": getattr(
                customer,
                "phone",
                ""
            ),

            "profile_image": customer.profile_image,

            "type": "REGISTERED",

            "total_orders": total_orders,

            "total_items": total_items,

            "total_spent": total_spent,

            "date_joined": customer.date_joined,

            "last_login": last_login,

            "last_order": (
                last_order.created_at
                if last_order
                else None
            ),

            "is_active": customer.is_active,

            "status": (
                "Active"
                if customer.is_active
                else "Inactive"
            ),

        })


    # =========================================================
    # GUEST CUSTOMERS
    # =========================================================

    guest_orders = (
        Order.objects
        .filter(
            customer__isnull=True
        )
        .prefetch_related("items")
        .order_by("-created_at")
    )


    guest_groups = {}


    for order in guest_orders:

        # -----------------------------------------------------
        # PHONE PRIMARY IDENTIFIER
        # -----------------------------------------------------

        phone = "".join(
            character
            for character in (order.phone or "")
            if character.isdigit()
        )


        # -----------------------------------------------------
        # EMAIL FALLBACK
        # -----------------------------------------------------

        email = (
            (order.email or "")
            .strip()
            .lower()
        )


        if phone:

            guest_key = f"phone:{phone}"

        elif email:

            guest_key = f"email:{email}"

        else:

            guest_key = f"order:{order.id}"


        # -----------------------------------------------------
        # CREATE GUEST GROUP
        # -----------------------------------------------------

        if guest_key not in guest_groups:

            guest_groups[guest_key] = {

                "id": guest_key,

                "name": order.full_name,

                "username": "",

                "email": order.email,

                "phone": order.phone,

                "profile_image": None,

                "type": "GUEST",

                "orders": [],

                "total_orders": 0,

                "total_items": 0,

                "total_spent": 0,

                "date_joined": order.created_at,

                "last_login": order.created_at,

                "last_order": order.created_at,

                "is_active": True,

                "status": "Guest",

            }


        guest = guest_groups[guest_key]


        # -----------------------------------------------------
        # ORDER COUNT
        # -----------------------------------------------------

        if order.status != "Cancelled":

            guest["orders"].append(
                order.id
            )

            guest["total_orders"] += 1


        # -----------------------------------------------------
        # ITEM QUANTITY
        # -----------------------------------------------------

        if order.status != "Cancelled":

            guest["total_items"] += sum(
                item.quantity
                for item in order.items.all()
            )


        # -----------------------------------------------------
        # SPENT
        # -----------------------------------------------------

        if order.status == "Delivered":

            guest["total_spent"] += (
                order.total_amount
            )


        # -----------------------------------------------------
        # FIRST ORDER
        # -----------------------------------------------------

        if order.created_at < guest["date_joined"]:

            guest["date_joined"] = (
                order.created_at
            )


        # -----------------------------------------------------
        # LAST ORDER / ACTIVITY
        # -----------------------------------------------------

        if order.created_at > guest["last_order"]:

            guest["last_order"] = (
                order.created_at
            )

            # Guest has no login.
            # Last order is therefore used as
            # their latest activity time.

            guest["last_login"] = (
                order.created_at
            )


    guest_customer_data = list(
        guest_groups.values()
    )


    # =========================================================
    # COMBINE REGISTERED + GUEST
    # =========================================================

    customers = (
        registered_customer_data
        + guest_customer_data
    )


    # =========================================================
    # DEFAULT SORT
    #
    # LATEST LOGIN / ACTIVITY FIRST
    #
    # Registered:
    #     last_login
    #
    # Guest:
    #     last_order / last activity
    #
    # Every customer already has last_login value.
    # =========================================================

    customers.sort(
        key=lambda customer: (
            customer["last_login"]
            or customer["date_joined"]
        ),
        reverse=True
    )

    search_query = request.GET.get("search", "").strip()
    type_filter = request.GET.get("type", "all").strip().lower()
    status_filter = request.GET.get("status", "all").strip().lower()
    sort_mode = request.GET.get("sort", "latest").strip().lower()

    if type_filter not in ["all", "registered", "guest"]:
        type_filter = "all"

    if status_filter not in ["all", "active", "inactive", "guest"]:
        status_filter = "all"

    if sort_mode not in ["latest", "purchase"]:
        sort_mode = "latest"

    if search_query:
        search_value = search_query.lower()
        customers = [
            customer
            for customer in customers
            if (
                search_value in str(customer["name"] or "").lower()
                or search_value in str(customer["username"] or "").lower()
                or search_value in str(customer["email"] or "").lower()
                or search_value in str(customer["phone"] or "").lower()
            )
        ]

    if type_filter != "all":
        customers = [
            customer
            for customer in customers
            if customer["type"].lower() == type_filter
        ]

    if status_filter != "all":
        if status_filter == "guest":
            customers = [
                customer
                for customer in customers
                if customer["type"] == "GUEST"
            ]
        else:
            customers = [
                customer
                for customer in customers
                if (
                    customer["type"] == "REGISTERED"
                    and (
                        (status_filter == "active" and customer["is_active"])
                        or (status_filter == "inactive" and not customer["is_active"])
                    )
                )
            ]

    if sort_mode == "purchase":
        customers.sort(
            key=lambda customer: (
                customer["total_orders"],
                customer["total_items"],
                customer["last_login"] or customer["date_joined"],
            ),
            reverse=True
        )
    else:
        customers.sort(
            key=lambda customer: (
                customer["last_login"]
                or customer["date_joined"]
            ),
            reverse=True
        )

    pagination = paginate_queryset(
        request,
        customers,
        per_page=20
    )

    customers = pagination["page_obj"].object_list

    # =========================================================
    # CUSTOMER COUNTS
    # =========================================================

    total_registered = len(
        registered_customer_data
    )

    total_guest = len(
        guest_customer_data
    )

    total_customers = (
        total_registered
        + total_guest
    )


    total_active = sum(
        1
        for customer in registered_customer_data
        if customer["is_active"]
    )


    total_inactive = sum(
        1
        for customer in registered_customer_data
        if not customer["is_active"]
    )


    # =========================================================
    # CONTEXT
    # =========================================================

    context = {

        "page_title": "Customers",

        "customers": customers,

        "page_obj": pagination["page_obj"],
        "query_string": pagination["query_string"],
        "page_numbers": pagination["page_numbers"],
        "search_query": search_query,
        "type_filter": type_filter,
        "status_filter": status_filter,
        "sort_mode": sort_mode,

        "customer_counts": {

            "total": total_customers,

            "registered": total_registered,

            "guest": total_guest,

            "active": total_active,

            "inactive": total_inactive,

        },

    }


    # =========================================================
    # RENDER
    # =========================================================

    return render(
        request,
        "admin_dashboard/customers.html",
        context
    )

def customer_details_page(request, customer_id):

    # =========================================================
    # REGISTERED CUSTOMER
    # =========================================================

    if customer_id.isdigit():

        customer = get_object_or_404(
            User,
            id=int(customer_id),
            is_staff=False
        )

        orders = (
            Order.objects
            .filter(customer=customer)
            .prefetch_related("items")
            .order_by("-created_at")
        )

        valid_orders = [
            order
            for order in orders
            if order.status != "Cancelled"
        ]

        total_orders = len(valid_orders)

        total_items = sum(
            item.quantity
            for order in valid_orders
            for item in order.items.all()
        )

        total_spent = sum(
            order.total_amount
            for order in valid_orders
            if order.status == "Delivered"
        )

        last_order = orders.first()

        context = {
            "page_title": "Customer Details",
            "customer": {
                "id": customer.id,
                "name": (
                    customer.get_full_name()
                    or customer.username
                ),
                "username": customer.username,
                "email": customer.email,
                "phone": "",
                "profile_image": customer.profile_image,
                "type": "REGISTERED",
                "status": (
                    "Active"
                    if customer.is_active
                    else "Inactive"
                ),
                "date_joined": customer.date_joined,
                "total_orders": total_orders,
                "total_items": total_items,
                "total_spent": total_spent,
                "last_order": last_order,
                "orders": valid_orders,
            },
        }

        return render(
            request,
            "admin_dashboard/customer_details.html",
            context
        )


    # =========================================================
    # GUEST CUSTOMER
    # =========================================================

    guest_orders = (
        Order.objects
        .filter(customer__isnull=True)
        .prefetch_related("items")
        .order_by("-created_at")
    )

    matched_orders = []

    for order in guest_orders:

        phone = "".join(
            character
            for character in (order.phone or "")
            if character.isdigit()
        )

        email = (
            (order.email or "")
            .strip()
            .lower()
        )

        if phone:
            guest_key = f"phone:{phone}"

        elif email:
            guest_key = f"email:{email}"

        else:
            guest_key = f"order:{order.id}"

        if guest_key == customer_id:
            matched_orders.append(order)


    if not matched_orders:
        return redirect("customers_page")


    first_order = min(
        matched_orders,
        key=lambda order: order.created_at
    )

    last_order = max(
        matched_orders,
        key=lambda order: order.created_at
    )

    valid_orders = [
        order
        for order in matched_orders
        if order.status != "Cancelled"
    ]

    total_orders = len(valid_orders)

    total_items = sum(
        item.quantity
        for order in valid_orders
        for item in order.items.all()
    )

    total_spent = sum(
        order.total_amount
        for order in valid_orders
        if order.status == "Delivered"
    )

    context = {
        "page_title": "Customer Details",
        "customer": {
            "id": customer_id,
            "name": first_order.full_name,
            "username": "",
            "email": first_order.email,
            "phone": first_order.phone,
            "profile_image": None,
            "type": "GUEST",
            "status": "Guest",
            "date_joined": first_order.created_at,
            "total_orders": total_orders,
            "total_items": total_items,
            "total_spent": total_spent,
            "last_order": last_order,
            "orders": valid_orders,
        },
    }

    return render(
        request,
        "admin_dashboard/customer_details.html",
        context
    )
