document.addEventListener("DOMContentLoaded", function () {

    const trigger = document.getElementById("mobileSearchTrigger");
    const overlay = document.getElementById("mobileSearchOverlay");
    const closeButton = document.getElementById("mobileSearchClose");
    const searchInput = document.getElementById("mobileSearchInput");
    const searchForm = document.getElementById("mobileSearchForm");

    if (!trigger || !overlay || !closeButton || !searchInput || !searchForm) {
        return;
    }

    function openSearch() {
        if (window.innerWidth > 650) return;

        overlay.classList.add("search-overlay-open");
        overlay.setAttribute("aria-hidden", "false");

        document.body.style.overflow = "hidden";

        setTimeout(function () {
            searchInput.focus();
        }, 200);
    }

    function closeSearch() {
        overlay.classList.remove("search-overlay-open");
        overlay.setAttribute("aria-hidden", "true");

        document.body.style.overflow = "";
    }

    trigger.addEventListener("click", openSearch);

    closeButton.addEventListener("click", closeSearch);

    overlay.addEventListener("click", function (event) {
        if (event.target === overlay) {
            closeSearch();
        }
    });

    searchForm.addEventListener("submit", function (event) {
        event.preventDefault();
        closeSearch();
    });

    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape") {
            closeSearch();
        }
    });

});