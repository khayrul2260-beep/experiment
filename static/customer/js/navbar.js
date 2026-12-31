document.addEventListener("DOMContentLoaded", function () {


    /* =====================================================
       ELEMENTS
    ===================================================== */

    const navbar = document.getElementById("nafiNavbar");

    const mobileToggle =
        document.getElementById("nafiMobileToggle");

    const mobileMenu =
        document.getElementById("nafiMobileMenu");

    const mobileClose =
        document.getElementById("nafiMobileClose");

    const mobileOverlay =
        document.getElementById("nafiMobileOverlay");


    /* =====================================================
       DESKTOP DROPDOWNS
    ===================================================== */

    const dropdowns =
        document.querySelectorAll(".nav-dropdown");


    dropdowns.forEach(function (dropdown) {

        const trigger =
            dropdown.querySelector(".dropdown-trigger");


        if (!trigger) {
            return;
        }


        trigger.addEventListener("click", function (event) {

            event.preventDefault();

            event.stopPropagation();


            const isOpen =
                dropdown.classList.contains("dropdown-open");


            /* Close all other dropdowns */

            dropdowns.forEach(function (item) {

                item.classList.remove("dropdown-open");

                const itemTrigger =
                    item.querySelector(".dropdown-trigger");

                if (itemTrigger) {

                    itemTrigger.setAttribute(
                        "aria-expanded",
                        "false"
                    );

                }

            });


            /* Open clicked dropdown */

            if (!isOpen) {

                dropdown.classList.add("dropdown-open");

                trigger.setAttribute(
                    "aria-expanded",
                    "true"
                );

            }

        });

    });


    /* =====================================================
       CLOSE DROPDOWN WHEN CLICKING OUTSIDE
    ===================================================== */

    document.addEventListener("click", function (event) {

        if (
            !event.target.closest(".nav-dropdown")
        ) {

            dropdowns.forEach(function (dropdown) {

                dropdown.classList.remove(
                    "dropdown-open"
                );


                const trigger =
                    dropdown.querySelector(
                        ".dropdown-trigger"
                    );


                if (trigger) {

                    trigger.setAttribute(
                        "aria-expanded",
                        "false"
                    );

                }

            });

        }

    });


    /* =====================================================
       MOBILE MENU OPEN
    ===================================================== */

    function openMobileMenu() {

        if (!mobileMenu) {
            return;
        }


        mobileMenu.classList.add("mobile-open");


        if (mobileOverlay) {

            mobileOverlay.classList.add(
                "mobile-open"
            );

        }


        document.body.classList.add(
            "nafi-menu-open"
        );


        if (mobileToggle) {

            mobileToggle.setAttribute(
                "aria-expanded",
                "true"
            );

        }


        mobileMenu.setAttribute(
            "aria-hidden",
            "false"
        );

    }


    /* =====================================================
       MOBILE MENU CLOSE
    ===================================================== */

    function closeMobileMenu() {

        if (!mobileMenu) {
            return;
        }


        mobileMenu.classList.remove(
            "mobile-open"
        );


        if (mobileOverlay) {

            mobileOverlay.classList.remove(
                "mobile-open"
            );

        }


        document.body.classList.remove(
            "nafi-menu-open"
        );


        if (mobileToggle) {

            mobileToggle.setAttribute(
                "aria-expanded",
                "false"
            );

        }


        mobileMenu.setAttribute(
            "aria-hidden",
            "true"
        );


        /* Close mobile dropdowns */

        const mobileDropdowns =
            document.querySelectorAll(
                ".mobile-nav-dropdown"
            );


        mobileDropdowns.forEach(
            function (dropdown) {

                dropdown.classList.remove(
                    "dropdown-open"
                );


                const trigger =
                    dropdown.querySelector(
                        ".mobile-dropdown-trigger"
                    );


                if (trigger) {

                    trigger.setAttribute(
                        "aria-expanded",
                        "false"
                    );

                }

            }
        );

    }


    /* =====================================================
       MOBILE TOGGLE BUTTON
    ===================================================== */

    if (mobileToggle) {

        mobileToggle.addEventListener(
            "click",
            function () {

                const isOpen =
                    mobileMenu &&
                    mobileMenu.classList.contains(
                        "mobile-open"
                    );


                if (isOpen) {

                    closeMobileMenu();

                } else {

                    openMobileMenu();

                }

            }
        );

    }


    /* =====================================================
       MOBILE CLOSE BUTTON
    ===================================================== */

    if (mobileClose) {

        mobileClose.addEventListener(
            "click",
            function () {

                closeMobileMenu();

            }
        );

    }


    /* =====================================================
       MOBILE OVERLAY CLICK
    ===================================================== */

    if (mobileOverlay) {

        mobileOverlay.addEventListener(
            "click",
            function () {

                closeMobileMenu();

            }
        );

    }


    /* =====================================================
       MOBILE DROPDOWNS
    ===================================================== */

    const mobileDropdowns =
        document.querySelectorAll(
            ".mobile-nav-dropdown"
        );


    mobileDropdowns.forEach(function (dropdown) {

        const trigger =
            dropdown.querySelector(
                ".mobile-dropdown-trigger"
            );


        if (!trigger) {
            return;
        }


        trigger.addEventListener(
            "click",
            function () {

                const isOpen =
                    dropdown.classList.contains(
                        "dropdown-open"
                    );


                /* Close other mobile dropdowns */

                mobileDropdowns.forEach(
                    function (item) {

                        item.classList.remove(
                            "dropdown-open"
                        );


                        const itemTrigger =
                            item.querySelector(
                                ".mobile-dropdown-trigger"
                            );


                        if (itemTrigger) {

                            itemTrigger.setAttribute(
                                "aria-expanded",
                                "false"
                            );

                        }

                    }
                );


                /* Open clicked dropdown */

                if (!isOpen) {

                    dropdown.classList.add(
                        "dropdown-open"
                    );


                    trigger.setAttribute(
                        "aria-expanded",
                        "true"
                    );

                }

            }
        );

    });


    /* =====================================================
       ESC KEY
    ===================================================== */

    document.addEventListener(
        "keydown",
        function (event) {

            if (event.key === "Escape") {

                /* Close desktop dropdowns */

                dropdowns.forEach(
                    function (dropdown) {

                        dropdown.classList.remove(
                            "dropdown-open"
                        );


                        const trigger =
                            dropdown.querySelector(
                                ".dropdown-trigger"
                            );


                        if (trigger) {

                            trigger.setAttribute(
                                "aria-expanded",
                                "false"
                            );

                        }

                    }
                );


                /* Close mobile menu */

                closeMobileMenu();

            }

        }
    );


    /* =====================================================
       NAVBAR SCROLL EFFECT
    ===================================================== */

    function handleNavbarScroll() {

        if (!navbar) {
            return;
        }


        if (window.scrollY > 30) {

            navbar.classList.add(
                "navbar-scrolled"
            );

        } else {

            navbar.classList.remove(
                "navbar-scrolled"
            );

        }

    }


    window.addEventListener(
        "scroll",
        handleNavbarScroll,
        { passive: true }
    );


    /* Run once when page loads */

    handleNavbarScroll();


    /* =====================================================
       CLOSE MOBILE MENU WHEN RESIZING TO DESKTOP
    ===================================================== */

    window.addEventListener(
        "resize",
        function () {

            if (window.innerWidth > 991) {

                closeMobileMenu();

            }

        }
    );
    
    
    /* =====================================================
       SAFALOOM LIVE PRODUCT SEARCH
    ===================================================== */
    
    const searchToggle = document.getElementById("liveSearchToggle");
    const searchPanel = document.getElementById("liveSearchPanel");
    const searchInput = document.getElementById("liveSearchInput");
    const searchResults = document.getElementById("liveSearchResults");
    
    if (searchToggle && searchPanel && searchInput && searchResults) {
    
        const searchUrl = searchPanel.dataset.searchUrl;
    
        let searchTimer = null;
        let activeController = null;
    
        function openSearch() {
        
            searchPanel.hidden = false;
            searchToggle.setAttribute("aria-expanded", "true");
        
            searchInput.focus();
        
        }
    
        function closeSearch() {
        
            searchPanel.hidden = true;
            searchToggle.setAttribute("aria-expanded", "false");
        
            searchResults.replaceChildren();
        
            searchInput.value = "";
        
            clearTimeout(searchTimer);
        
            if (activeController) {
                activeController.abort();
                activeController = null;
            }
        
        }
    
        searchToggle.addEventListener("click", function () {
        
            if (searchPanel.hidden) {
                openSearch();
            } else {
                closeSearch();
            }
        
        });
    
        document.addEventListener("click", function (event) {
        
            if (
                !searchPanel.contains(event.target) &&
                !searchToggle.contains(event.target)
            ) {
                closeSearch();
            }
        
        });
    
        function showSearchMessage(message) {
        
            searchResults.replaceChildren();
        
            const messageElement = document.createElement("div");
        
            messageElement.className = "live-search-message";
            messageElement.textContent = message;
        
            searchResults.appendChild(messageElement);
        
        }
    
        function renderSearchResults(products) {
        
            searchResults.replaceChildren();
        
            if (!products.length) {
                showSearchMessage("No products found.");
                return;
            }
        
            products.forEach(function (product) {
            
                const link = document.createElement("a");
            
                link.className = "live-search-item";
                link.href = product.url;
                link.setAttribute("role", "option");
            
                const image = document.createElement("img");
            
                image.className = "live-search-image";
                image.alt = product.name;
                image.loading = "lazy";
            
                if (product.image) {
                    image.src = product.image;
                }
            
                const details = document.createElement("div");
                details.className = "live-search-details";
            
                const name = document.createElement("div");
                name.className = "live-search-name";
                name.textContent = product.name;
            
                const code = document.createElement("div");
                code.className = "live-search-code";
                code.textContent = product.product_code || "";
            
                const price = document.createElement("div");
                price.className = "live-search-price";
                price.textContent = "৳" + product.price;
            
                details.appendChild(name);
                details.appendChild(code);
                details.appendChild(price);
            
                link.appendChild(image);
                link.appendChild(details);
            
                if (product.is_out_of_stock) {
                
                    const status = document.createElement("span");
                
                    status.className = "live-search-stock";
                    status.textContent = "Out of Stock";
                
                    link.appendChild(status);
                
                }
            
                searchResults.appendChild(link);
            
            });
        
            const viewAll = document.createElement("button");
        
            viewAll.type = "submit";
            viewAll.className = "live-search-view-all";
            viewAll.textContent = "VIEW ALL RESULTS";
        
            viewAll.addEventListener("click", function () {
            
                searchPanel.querySelector("form").requestSubmit();
            
            });
        
            searchResults.appendChild(viewAll);
        
        }
    
        async function fetchSearchResults(query) {
        
            if (activeController) {
                activeController.abort();
            }
        
            activeController = new AbortController();
        
            showSearchMessage("Searching...");
        
            try {
            
                const url = new URL(
                    searchUrl,
                    window.location.origin
                );
            
                url.searchParams.set("q", query);
            
                const response = await fetch(url, {
                    method: "GET",
                    credentials: "same-origin",
                    cache: "no-store",
                    signal: activeController.signal,
                    headers: {
                        "X-Requested-With": "XMLHttpRequest"
                    }
                });
            
                if (!response.ok) {
                    throw new Error("Search request failed.");
                }
            
                const data = await response.json();
            
                if (searchInput.value.trim() !== query) {
                    return;
                }
            
                renderSearchResults(data.results || []);
            
            } catch (error) {
            
                if (error.name === "AbortError") {
                    return;
                }
            
                console.error("SAFALOOM Live Search Error:", error);
            
                showSearchMessage("Unable to search. Please try again.");
            
            }
        
        }
    
        searchInput.addEventListener("input", function () {
        
            const query = searchInput.value.trim();
        
            clearTimeout(searchTimer);
        
            if (activeController) {
                activeController.abort();
            }
        
            if (query.length < 2) {
            
                searchResults.replaceChildren();
            
                if (query.length === 1) {
                    showSearchMessage("Type at least 2 characters.");
                }
            
                return;
            
            }
        
            searchTimer = setTimeout(function () {
            
                fetchSearchResults(query);
            
            }, 300);
        
        });
    
        searchInput.addEventListener("keydown", function (event) {
        
            if (event.key === "Escape") {
                closeSearch();
            }
        
        });
    
    }

    /* =====================================================
       SAFALOOM LIVE NOTIFICATION SYSTEM
    ===================================================== */

    const notificationBadge = document.getElementById(
        "navbarNotificationBadge"
    );

    if (notificationBadge) {

        const pollUrl = notificationBadge.dataset.pollUrl;

        let lastCheckedAt = new Date().toISOString();

        const POLL_INTERVAL = 20000;
        const TOAST_DURATION = 4000;
        const MAX_TOASTS = 3;

        let isPolling = false;

        /* =====================================
           TOAST CONTAINER
        ===================================== */

        let toastContainer = document.getElementById(
            "safaloomNotificationToasts"
        );

        if (!toastContainer) {

            toastContainer = document.createElement("div");
            toastContainer.id = "safaloomNotificationToasts";

            toastContainer.setAttribute("aria-live", "polite");
            toastContainer.setAttribute("aria-atomic", "false");

            document.body.appendChild(toastContainer);

        }

        /* =====================================
           PREMIUM TOAST STYLES
        ===================================== */

        if (!document.getElementById("safaloomNotificationToastStyles")) {

            const style = document.createElement("style");
            style.id = "safaloomNotificationToastStyles";

            style.textContent = `
                #safaloomNotificationToasts {
                    position: fixed;
                    top: 90px;
                    right: 22px;
                    z-index: 99999;
                    width: min(390px, calc(100vw - 30px));
                    display: flex;
                    flex-direction: column;
                    gap: 12px;
                    pointer-events: none;
                }

                .safaloom-notification-toast {
                    position: relative;
                    display: flex;
                    gap: 13px;
                    padding: 17px;
                    background: #0c1020;
                    color: #fff;
                    border: 1px solid rgba(30,155,255,.22);
                    border-radius: 13px;
                    box-shadow: 0 15px 45px rgba(0,0,0,.42);
                    overflow: hidden;
                    opacity: 0;
                    transform: translateX(25px);
                    transition: opacity .3s ease, transform .3s ease;
                    pointer-events: auto;
                }

                .safaloom-notification-toast.show {
                    opacity: 1;
                    transform: translateX(0);
                }

                .safaloom-notification-toast.hide {
                    opacity: 0;
                    transform: translateX(25px);
                }

                .safaloom-toast-icon {
                    width: 38px;
                    height: 38px;
                    min-width: 38px;
                    display: flex;
                    align-items: center;
                    justify-content: center;
                    border-radius: 10px;
                    background: rgba(30,155,255,.12);
                    color: #35a5ff;
                    font-size: 18px;
                }

                .safaloom-toast-content {
                    flex: 1;
                    min-width: 0;
                    padding-right: 15px;
                }

                .safaloom-toast-heading {
                    color: #35a5ff;
                    font-size: 10px;
                    font-weight: 700;
                    letter-spacing: 1.2px;
                    margin-bottom: 6px;
                }

                .safaloom-toast-title {
                    font-size: 14px;
                    font-weight: 700;
                    line-height: 1.4;
                    margin-bottom: 5px;
                    overflow-wrap: anywhere;
                }

                .safaloom-toast-message {
                    color: rgba(255,255,255,.68);
                    font-size: 12px;
                    line-height: 1.6;
                    overflow-wrap: anywhere;
                }

                .safaloom-toast-link {
                    display: inline-block;
                    margin-top: 10px;
                    color: #35a5ff;
                    font-size: 11px;
                    font-weight: 700;
                    letter-spacing: .5px;
                    text-decoration: none;
                }

                .safaloom-toast-link:hover {
                    color: #8acbff;
                }

                .safaloom-toast-close {
                    position: absolute;
                    top: 12px;
                    right: 12px;
                    width: 25px;
                    height: 25px;
                    border: 0;
                    border-radius: 6px;
                    background: transparent;
                    color: rgba(255,255,255,.55);
                    font-size: 19px;
                    cursor: pointer;
                    display: flex;
                    align-items: center;
                    justify-content: center;
                }

                .safaloom-toast-close:hover {
                    background: rgba(255,255,255,.08);
                    color: #fff;
                }

                .safaloom-toast-progress {
                    position: absolute;
                    bottom: 0;
                    left: 0;
                    height: 2px;
                    width: 100%;
                    background: #1e9bff;
                    transform-origin: left;
                    animation: safaloomToastProgress 4s linear forwards;
                }

                @keyframes safaloomToastProgress {
                    from { transform: scaleX(1); }
                    to { transform: scaleX(0); }
                }

                @media (max-width: 575px) {
                    #safaloomNotificationToasts {
                        top: 75px;
                        right: 15px;
                        width: calc(100vw - 30px);
                    }
                }

                @media (prefers-reduced-motion: reduce) {
                    .safaloom-notification-toast {
                        transition: none;
                    }

                    .safaloom-toast-progress {
                        animation: none;
                    }
                }
            `;

            document.head.appendChild(style);

        }

        /* =====================================
           UPDATE NAVBAR BADGE
        ===================================== */

        function updateNotificationBadge(count) {

            const unreadCount = Math.max(
                0,
                Number(count) || 0
            );

            notificationBadge.textContent =
                unreadCount > 99 ? "99+" : unreadCount;

            notificationBadge.hidden = unreadCount <= 0;

        }

        /* =====================================
           REMOVE TOAST
        ===================================== */

        function removeToast(toast) {

            if (!toast || toast.classList.contains("hide")) {
                return;
            }

            toast.classList.remove("show");
            toast.classList.add("hide");

            setTimeout(function () {
                toast.remove();
            }, 300);

        }

        /* =====================================
           SHOW TOAST
        ===================================== */

        function showNotificationToast(notification) {

            // Maximum three visible Toasts.
            while (toastContainer.children.length >= MAX_TOASTS) {
                toastContainer.firstElementChild.remove();
            }

            const toast = document.createElement("div");
            toast.className = "safaloom-notification-toast";

            const icon = document.createElement("div");
            icon.className = "safaloom-toast-icon";
            icon.innerHTML = '<i class="bi bi-bell-fill"></i>';

            const content = document.createElement("div");
            content.className = "safaloom-toast-content";

            const heading = document.createElement("div");
            heading.className = "safaloom-toast-heading";
            heading.textContent = "SAFALOOM · NEW UPDATE";

            const title = document.createElement("div");
            title.className = "safaloom-toast-title";
            title.textContent = notification.title || "New Notification";

            const message = document.createElement("div");
            message.className = "safaloom-toast-message";
            message.textContent = notification.message || "";

            content.appendChild(heading);
            content.appendChild(title);
            content.appendChild(message);

            if (notification.action_url) {

                const link = document.createElement("a");

                link.className = "safaloom-toast-link";
                link.textContent = "VIEW DETAILS →";
                link.href = notification.action_url;

                content.appendChild(link);

            }

            const closeButton = document.createElement("button");

            closeButton.type = "button";
            closeButton.className = "safaloom-toast-close";
            closeButton.setAttribute("aria-label", "Close notification");
            closeButton.textContent = "×";

            closeButton.addEventListener("click", function () {
                removeToast(toast);
            });

            const progress = document.createElement("div");
            progress.className = "safaloom-toast-progress";

            toast.appendChild(icon);
            toast.appendChild(content);
            toast.appendChild(closeButton);
            toast.appendChild(progress);

            toastContainer.appendChild(toast);

            requestAnimationFrame(function () {
                toast.classList.add("show");
            });

            setTimeout(function () {
                removeToast(toast);
            }, TOAST_DURATION);

        }

        /* =====================================
           FETCH NOTIFICATIONS
        ===================================== */

        async function pollNotifications() {

            if (isPolling || !pollUrl) {
                return;
            }

            isPolling = true;

            try {

                const url = new URL(
                    pollUrl,
                    window.location.origin
                );

                url.searchParams.set("since", lastCheckedAt);

                const response = await fetch(url.toString(), {
                    method: "GET",
                    credentials: "same-origin",
                    cache: "no-store",
                    headers: {
                        "X-Requested-With": "XMLHttpRequest"
                    }
                });

                if (!response.ok) {
                    throw new Error("Notification request failed.");
                }

                const data = await response.json();

                updateNotificationBadge(data.unread_count);

                if (Array.isArray(data.notifications)) {

                    data.notifications
                        .reverse()
                        .forEach(function (notification) {
                            showNotificationToast(notification);
                        });

                }

                if (data.server_time) {
                    lastCheckedAt = data.server_time;
                }

            } catch (error) {

                console.error(
                    "SAFALOOM Notification Error:",
                    error
                );

            } finally {

                isPolling = false;

            }

        }

        /* =====================================
           START POLLING
        ===================================== */

        pollNotifications();

        setInterval(
            pollNotifications,
            POLL_INTERVAL
        );

    }


});