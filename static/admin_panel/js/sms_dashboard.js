
document.addEventListener("DOMContentLoaded", function () {

    const modal = document.getElementById("smsModal");
    const openBtn = document.getElementById("openSmsModal");
    const closeBtn = document.getElementById("closeSmsModal");
    const cancelBtn = document.getElementById("cancelSmsModal");

    const form = document.getElementById("manualSmsForm");
    const recipientInput = document.getElementById("smsRecipient");
    const messageInput = document.getElementById("smsMessage");
    const charCount = document.getElementById("smsCharCount");
    const sendBtn = document.getElementById("sendManualSmsBtn");

    if (!modal || !openBtn || !closeBtn || !cancelBtn) {
        return;
    }

    // Create inline response message
    const modalBody = modal.querySelector(".sms-modal-body");
    const feedback = document.createElement("div");

    feedback.className = "sms-form-feedback";
    feedback.hidden = true;
    feedback.setAttribute("role", "alert");

    if (modalBody) {
        modalBody.prepend(feedback);
    }

    function showFeedback(message, type = "error") {
        feedback.textContent = message;
        feedback.className = "sms-form-feedback " + type;
        feedback.hidden = false;
    }

    function hideFeedback() {
        feedback.hidden = true;
        feedback.textContent = "";
    }

    // Open Modal
    function openModal() {
        modal.hidden = false;
        document.body.style.overflow = "hidden";
        hideFeedback();

        setTimeout(function () {
            recipientInput.focus();
        }, 100);
    }

    // Close Modal
    function closeModal() {
        if (sendBtn && sendBtn.disabled) {
            return;
        }

        modal.hidden = true;
        document.body.style.overflow = "";

        if (form) {
            form.reset();
        }

        if (charCount) {
            charCount.textContent = "0 characters";
        }

        hideFeedback();
        openBtn.focus();
    }

    openBtn.addEventListener("click", openModal);
    closeBtn.addEventListener("click", closeModal);
    cancelBtn.addEventListener("click", closeModal);

    // Close by Clicking Outside
    modal.addEventListener("click", function (event) {
        if (event.target === modal) {
            closeModal();
        }
    });

    // Close with Escape
    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape" && !modal.hidden) {
            closeModal();
        }
    });

    // Character Counter
    if (messageInput && charCount) {
        messageInput.addEventListener("input", function () {
            const length = messageInput.value.length;

            charCount.textContent =
                length + (length === 1 ? " character" : " characters");
        });
    }

    // Manual SMS Submission
    if (form && sendBtn) {
        form.addEventListener("submit", async function (event) {

            event.preventDefault();
            hideFeedback();

            const url = form.dataset.url;
            const csrfInput = form.querySelector(
                'input[name="csrfmiddlewaretoken"]'
            );

            if (!url || !csrfInput) {
                showFeedback("Unable to submit the request. Please refresh the page.");
                return;
            }

            const originalButtonHTML = sendBtn.innerHTML;

            sendBtn.disabled = true;
            sendBtn.innerHTML = "Sending...";

            try {
                const response = await fetch(url, {
                    method: "POST",
                    body: new FormData(form),
                    headers: {
                        "X-CSRFToken": csrfInput.value,
                        "X-Requested-With": "XMLHttpRequest"
                    },
                    credentials: "same-origin"
                });

                const data = await response.json();

                if (!response.ok || !data.success) {
                    throw new Error(
                        data.error || "Unable to send SMS."
                    );
                }

                showFeedback(
                    data.message || "SMS request completed successfully.",
                    "success"
                );

                form.reset();

                if (charCount) {
                    charCount.textContent = "0 characters";
                }

            } catch (error) {
                showFeedback(
                    error.message || "Something went wrong. Please try again."
                );

            } finally {
                sendBtn.disabled = false;
                sendBtn.innerHTML = originalButtonHTML;
            }
        });
    }

});