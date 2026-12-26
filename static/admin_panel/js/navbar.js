
document.addEventListener("DOMContentLoaded", function () {

    const profileCard = document.getElementById("adminProfileCard");
    const profileTrigger = document.getElementById("adminProfileTrigger");

    if (!profileCard || !profileTrigger) return;

    function closeProfileCard() {
        profileCard.classList.remove("profile-card-open");
        profileTrigger.setAttribute("aria-expanded", "false");
    }

    profileTrigger.addEventListener("click", function (event) {
        if (window.innerWidth > 768) return;

        event.stopPropagation();

        const isOpen = profileCard.classList.toggle("profile-card-open");

        profileTrigger.setAttribute("aria-expanded", String(isOpen));
    });

    profileCard.addEventListener("click", function (event) {
        event.stopPropagation();
    });

    document.addEventListener("click", closeProfileCard);

    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape") {
            closeProfileCard();
        }
    });

    window.addEventListener("resize", function () {
        if (window.innerWidth > 768) {
            closeProfileCard();
        }
    });

});
