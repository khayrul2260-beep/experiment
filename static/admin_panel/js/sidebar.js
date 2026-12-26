
document.addEventListener("DOMContentLoaded", function () {

    const sidebar = document.body;

    /* ==========================================
       DESKTOP SIDEBAR COLLAPSE
    ========================================== */

    const collapseBtn = document.getElementById("sidebarCollapseBtn");

    if (collapseBtn) {

        const STORAGE_KEY = "nafi_sidebar_collapsed";

        // Apply collapsed / expanded state
        function setSidebarState(collapsed) {

            sidebar.classList.toggle("sidebar-collapsed", collapsed);

            collapseBtn.setAttribute(
                "aria-label",
                collapsed ? "Expand sidebar" : "Collapse sidebar"
            );

            collapseBtn.setAttribute(
                "title",
                collapsed ? "Expand sidebar" : "Collapse sidebar"
            );

            const icon = collapseBtn.querySelector("i");

            if (icon) {
                icon.className = collapsed
                    ? "bi bi-chevron-right"
                    : "bi bi-chevron-left";
            }

            try {
                localStorage.setItem(
                    STORAGE_KEY,
                    collapsed ? "true" : "false"
                );
            } catch (error) {
                // Continue without saving the preference.
            }
        }

        // Restore previous sidebar state
        let savedState = false;

        try {
            savedState = localStorage.getItem(STORAGE_KEY) === "true";
        } catch (error) {
            savedState = false;
        }

        setSidebarState(savedState);

        // Toggle sidebar on button click
        collapseBtn.addEventListener("click", function () {

            const isCollapsed = sidebar.classList.contains("sidebar-collapsed");

            setSidebarState(!isCollapsed);

        });

    }


    /* ==========================================
       MOBILE SIDEBAR DRAWER
    ========================================== */

    const mobileTrigger = document.getElementById("mobileSidebarTrigger");
    const mobileSidebar = document.getElementById("mobileSidebar");
    const mobileOverlay = document.getElementById("mobileSidebarOverlay");
    const mobileClose = document.getElementById("mobileSidebarClose");

    function openMobileSidebar() {

        if (!mobileTrigger || !mobileSidebar) return;

        document.body.classList.add("mobile-sidebar-open");

        mobileTrigger.setAttribute("aria-expanded", "true");
        mobileSidebar.setAttribute("aria-hidden", "false");

        if (mobileClose) {
            mobileClose.focus();
        }

    }


    function closeMobileSidebar() {

        if (!mobileTrigger || !mobileSidebar) return;

        document.body.classList.remove("mobile-sidebar-open");

        mobileTrigger.setAttribute("aria-expanded", "false");
        mobileSidebar.setAttribute("aria-hidden", "true");

        mobileTrigger.focus();

    }


    // Open sidebar
    if (mobileTrigger) {

        mobileTrigger.addEventListener("click", function () {

            openMobileSidebar();

        });

    }


    // Close button
    if (mobileClose) {

        mobileClose.addEventListener("click", function () {

            closeMobileSidebar();

        });

    }


    // Close when clicking outside sidebar
    if (mobileOverlay) {

        mobileOverlay.addEventListener("click", function () {

            closeMobileSidebar();

        });

    }


    // Close with Escape key
    document.addEventListener("keydown", function (event) {

        if (
            event.key === "Escape" &&
            document.body.classList.contains("mobile-sidebar-open")
        ) {

            closeMobileSidebar();

        }

    });


    /* ==========================================
       SIDEBAR MENU TOOLTIPS
    ========================================== */

    document.querySelectorAll(".sidebar-menu a").forEach(function (link) {

        const label = link.querySelector("span");

        if (label && label.textContent.trim()) {

            link.setAttribute("title", label.textContent.trim());

        }

    });


    // Profile tooltip
    const profile = document.querySelector(".sidebar-profile");
    const profileName = document.querySelector(".sidebar-profile-name");

    if (profile && profileName) {

        profile.setAttribute("title", profileName.textContent.trim());

    }


    // Logout tooltip
    const logoutBtn = document.querySelector(".logout-btn");

    if (logoutBtn) {

        logoutBtn.setAttribute("title", "Logout");

    }

});
