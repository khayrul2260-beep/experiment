
document.addEventListener("DOMContentLoaded", () => {
  "use strict";

  /* =========================================================
     ELEMENTS
  ========================================================= */

  const searchInput = document.getElementById("inventorySearch");
  const stockFilter = document.getElementById("stockStatusFilter");
  const categoryFilter = document.getElementById("inventoryCategoryFilter");
  const filterForm = document.getElementById("inventoryFilters");
  const refreshButton = document.getElementById("inventoryRefreshBtn");

  const modal = document.getElementById("inventoryStockModal");
  const modalOverlay = modal?.querySelector(".inventory-modal-overlay");
  const modalClose = document.getElementById("inventoryModalClose");
  const modalCancel = document.getElementById("inventoryModalCancel");
  const modalSave = document.getElementById("inventoryModalSave");

  const modalProductName = document.getElementById("inventoryModalProductName");
  const modalTotal = document.getElementById("inventoryModalTotal");

  const stockInputGrid = document.getElementById("inventoryStockInputGrid");
  const generalStockField = document.getElementById("inventoryGeneralStockField");
  const generalStockInput = document.getElementById("inventoryGeneralStockInput");
  const modalNote = document.getElementById("inventoryModalNote");

  const emptyState = document.getElementById("inventoryEmptyState");

  /* =========================================================
     STATE
  ========================================================= */

  let activeProductId = null;
  let activeProductRow = null;
  let activeMobileCard = null;
  let activeStockData = null;
  let searchTimer = null;

  /* =========================================================
     CSRF
  ========================================================= */

  function getCSRFToken() {
    const csrfInput = document.querySelector(
      "#inventoryCsrfForm input[name='csrfmiddlewaretoken']"
    );

    if (csrfInput) {
      return csrfInput.value;
    }

    const cookies = document.cookie.split(";");

    for (let cookie of cookies) {
      cookie = cookie.trim();

      if (cookie.startsWith("csrftoken=")) {
        return decodeURIComponent(
          cookie.substring("csrftoken=".length)
        );
      }
    }

    return "";
  }

  /* =========================================================
     STOCK STATUS
  ========================================================= */

  function getStockStatus(total) {
    total = Number(total) || 0;

    if (total === 0) return "out-of-stock";
    if (total <= 5) return "low-stock";

    return "in-stock";
  }

  function getStatusLabel(status) {
    if (status === "in-stock") return "In Stock";
    if (status === "low-stock") return "Low Stock";

    return "Out of Stock";
  }

  function updateStatusElement(element, status) {
    if (!element) return;

    element.className = "inventory-status";
    element.classList.add(`status-${status}`);
    element.textContent = getStatusLabel(status);
  }

  /* =========================================================
     STOCK INPUT HELPERS
  ========================================================= */

  function getInputValue(input) {
    if (!input) return 0;

    const value = Number.parseInt(input.value, 10);

    if (Number.isNaN(value) || value < 0) {
      return 0;
    }

    return value;
  }

  function getDynamicStockInputs() {
    if (!stockInputGrid) return [];

    return Array.from(
      stockInputGrid.querySelectorAll(".inventory-dynamic-stock-input")
    );
  }

  function calculateModalTotal() {
    let total = 0;

    if (generalStockField && generalStockField.style.display !== "none") {
      total = getInputValue(generalStockInput);
    } else {
      getDynamicStockInputs().forEach((input) => {
        total += getInputValue(input);
      });
    }

    if (modalTotal) {
      modalTotal.textContent = total;
    }

    return total;
  }

  function normalizeStockInput(input) {
    if (!input) return;

    let value = Number.parseInt(input.value, 10);

    if (Number.isNaN(value) || value < 0) {
      value = 0;
    }

    input.value = value;
    calculateModalTotal();
  }

  /* =========================================================
     CREATE DYNAMIC SIZE INPUT
  ========================================================= */

  function createSizeInput(size) {
    const field = document.createElement("div");
    field.className = "inventory-stock-field";

    const label = document.createElement("label");
    label.textContent = `Size ${size.name}`;

    const input = document.createElement("input");
    input.type = "number";
    input.min = "0";
    input.step = "1";
    input.inputMode = "numeric";
    input.value = Number(size.stock) || 0;
    input.name = `stock_${size.id}`;
    input.dataset.sizeId = size.id;
    input.className = "inventory-dynamic-stock-input";
    input.setAttribute("aria-label", `Stock for size ${size.name}`);

    label.htmlFor = `inventoryStockSize${size.id}`;
    input.id = `inventoryStockSize${size.id}`;

    field.appendChild(label);
    field.appendChild(input);

    return field;
  }

  /* =========================================================
     GET PRODUCT STOCK DATA
  ========================================================= */

  function getProductStockData(button) {
    let dataElement = null;

    if (button.closest(".inventory-mobile-card")) {
      const card = button.closest(".inventory-mobile-card");
      dataElement = card.querySelector(".inventory-stock-data");
    } else {
      const row = button.closest(".inventory-row");
      const dataRow = row?.nextElementSibling;

      if (dataRow?.classList.contains("inventory-stock-data-row")) {
        dataElement = dataRow.querySelector(".inventory-stock-data");
      }
    }

    if (!dataElement) {
      return null;
    }

    const hasSizes = dataElement.dataset.hasSizes === "true";

    const sizes = Array.from(
      dataElement.querySelectorAll("[data-size-id]")
    ).map((element) => ({
      id: element.dataset.sizeId,
      name: element.dataset.sizeName,
      stock: Number(element.dataset.stock) || 0
    }));

    return {
      hasSizes,
      sizes,
      generalStock: Number(dataElement.dataset.generalStock) || 0
    };
  }

  /* =========================================================
     OPEN MODAL
  ========================================================= */

  function openStockModal(button) {
    if (!button || !modal) return;

    activeProductId = button.dataset.productId || null;

    activeProductRow = document.querySelector(
      `.inventory-row[data-product-id="${activeProductId}"]`
    );

    activeMobileCard = document.querySelector(
      `.inventory-mobile-card[data-product-id="${activeProductId}"]`
    );

    activeStockData = getProductStockData(button);

    if (!activeProductId || !activeStockData) {
      showInventoryMessage(
        "Unable to load product stock information.",
        "error"
      );
      return;
    }

    modalProductName.textContent =
      button.dataset.productName || "Product";

    stockInputGrid.innerHTML = "";

    if (activeStockData.hasSizes) {
      generalStockField.style.display = "none";
      stockInputGrid.style.display = "grid";

      if (activeStockData.sizes.length === 0) {
        const message = document.createElement("p");
        message.className = "inventory-no-stock-config";
        message.textContent = "No sizes are configured for this category.";
        stockInputGrid.appendChild(message);
      } else {
        activeStockData.sizes.forEach((size) => {
          stockInputGrid.appendChild(createSizeInput(size));
        });
      }

      modalNote.textContent =
        "Stock is managed separately for each configured size. Total stock is calculated automatically.";
    } else {
      stockInputGrid.style.display = "none";
      generalStockField.style.display = "block";

      generalStockInput.value = activeStockData.generalStock;

      modalNote.textContent =
        "This product does not use sizes. Update its total available stock.";
    }

    calculateModalTotal();

    modal.classList.add("is-open");
    modal.setAttribute("aria-hidden", "false");
    document.body.classList.add("inventory-modal-open");

    setTimeout(() => {
      const firstInput = activeStockData.hasSizes
        ? stockInputGrid.querySelector("input")
        : generalStockInput;

      firstInput?.focus();
    }, 100);
  }

  /* =========================================================
     CLOSE MODAL
  ========================================================= */

  function closeStockModal() {
    if (!modal) return;

    modal.classList.remove("is-open");
    modal.setAttribute("aria-hidden", "true");
    document.body.classList.remove("inventory-modal-open");

    activeProductId = null;
    activeProductRow = null;
    activeMobileCard = null;
    activeStockData = null;
  }

  /* =========================================================
     MANAGE BUTTONS
  ========================================================= */

  document.addEventListener("click", (event) => {
    const button = event.target.closest(".inventory-manage-btn");

    if (button) {
      openStockModal(button);
    }
  });

  /* =========================================================
     MODAL INPUT EVENTS
  ========================================================= */

  if (stockInputGrid) {
    stockInputGrid.addEventListener("input", (event) => {
      if (event.target.matches(".inventory-dynamic-stock-input")) {
        normalizeStockInput(event.target);
      }
    });

    stockInputGrid.addEventListener("change", (event) => {
      if (event.target.matches(".inventory-dynamic-stock-input")) {
        normalizeStockInput(event.target);
      }
    });
  }

  if (generalStockInput) {
    generalStockInput.addEventListener("input", () => {
      normalizeStockInput(generalStockInput);
    });

    generalStockInput.addEventListener("change", () => {
      normalizeStockInput(generalStockInput);
    });
  }

  /* =========================================================
     UPDATE STOCK DISPLAY
  ========================================================= */

  function updateStockDisplay(container, data) {
    if (!container) return;

    if (data.has_sizes) {
      data.sizes.forEach((size) => {
        const chip = container.querySelector(
          `[data-size-id="${size.id}"]`
        );

        const stockElement = chip?.querySelector("[data-size-stock]");

        if (stockElement) {
          stockElement.textContent = size.stock;
        }
      });
    } else {
      const generalElement = container.querySelector("[data-general-stock]");

      if (generalElement) {
        generalElement.textContent = data.general_stock;
      }
    }

    const totalElement = container.querySelector("[data-total]");

    if (totalElement) {
      totalElement.textContent = data.total;
    }
  }

  /* =========================================================
     UPDATE STOCK DATA SOURCE
  ========================================================= */

  function updateStockDataSource(container, data) {
    if (!container) return;

    container.dataset.hasSizes = data.has_sizes ? "true" : "false";
    container.dataset.generalStock = data.general_stock;

    container.querySelectorAll("[data-size-id]").forEach((element) => {
      element.remove();
    });

    data.sizes.forEach((size) => {
      const element = document.createElement("span");

      element.dataset.sizeId = size.id;
      element.dataset.sizeName = size.name;
      element.dataset.stock = size.stock;

      container.appendChild(element);
    });
  }

  /* =========================================================
     UPDATE TABLE ROW
  ========================================================= */

  function updateTableRow(row, data) {
    if (!row) return;

    updateStockDisplay(row, data);

    const statusElement = row.querySelector("[data-status-element]");
    updateStatusElement(statusElement, data.status);

    const updatedElement = row.querySelector("[data-updated-element]");

    if (updatedElement) {
      updatedElement.textContent = data.updated_at;
    }

    row.dataset.status = data.status;
    row.dataset.total = data.total;

    const dataRow = row.nextElementSibling;

    if (dataRow?.classList.contains("inventory-stock-data-row")) {
      const stockDataElement = dataRow.querySelector(".inventory-stock-data");
      updateStockDataSource(stockDataElement, data);
    }
  }

  /* =========================================================
     UPDATE MOBILE CARD
  ========================================================= */

  function updateMobileCard(card, data) {
    if (!card) return;

    updateStockDisplay(card, data);

    const statusElement = card.querySelector("[data-status-element]");
    updateStatusElement(statusElement, data.status);

    const updatedElement = card.querySelector("[data-updated-element]");

    if (updatedElement) {
      updatedElement.textContent = `Updated ${data.updated_at}`;
    }

    const stockDataElement = card.querySelector(".inventory-stock-data");
    updateStockDataSource(stockDataElement, data);

    card.dataset.status = data.status;
    card.dataset.total = data.total;
  }

  /* =========================================================
     UPDATE SUMMARY COUNTS
  ========================================================= */

  function updateSummaryCounts(previousStatus, newStatus) {
    if (!previousStatus || !newStatus || previousStatus === newStatus) {
      return;
    }

    const statusElements = {
      "in-stock": document.getElementById("inStockCount"),
      "low-stock": document.getElementById("lowStockCount"),
      "out-of-stock": document.getElementById("outOfStockCount")
    };

    if (statusElements[previousStatus]) {
      statusElements[previousStatus].textContent = Math.max(
        0,
        Number(statusElements[previousStatus].textContent || 0) - 1
      );
    }

    if (statusElements[newStatus]) {
      statusElements[newStatus].textContent =
        Number(statusElements[newStatus].textContent || 0) + 1;
    }
  }

  /* =========================================================
     SEARCH AND FILTER
  ========================================================= */

  if (searchInput) {
    searchInput.addEventListener("input", () => {
      window.clearTimeout(searchTimer);

      searchTimer = window.setTimeout(() => {
        filterForm?.submit();
      }, 350);
    });
  }

  if (stockFilter) {
    stockFilter.addEventListener("change", () => {
      filterForm?.submit();
    });
  }

  if (categoryFilter) {
    categoryFilter.addEventListener("change", () => {
      filterForm?.submit();
    });
  }

  /* =========================================================
     SAVE STOCK
  ========================================================= */

  async function saveStock() {
    if (!activeProductId || !activeStockData) {
      showInventoryMessage("No product selected.", "error");
      return;
    }

    if (activeStockData.hasSizes && activeStockData.sizes.length === 0) {
      showInventoryMessage("No sizes are configured for this product.", "error");
      return;
    }

    const total = calculateModalTotal();

    const formData = new FormData();

    formData.append("product_id", activeProductId);

    if (activeStockData.hasSizes) {
      getDynamicStockInputs().forEach((input) => {
        const value = Number.parseInt(input.value, 10);

        if (Number.isNaN(value) || value < 0) {
          return;
        }

        formData.append(
          `stock_${input.dataset.sizeId}`,
          value
        );
      });
    } else {
      const value = Number.parseInt(generalStockInput.value, 10);

      if (Number.isNaN(value) || value < 0) {
        showInventoryMessage("Enter a valid stock quantity.", "error");
        return;
      }

      formData.append("general_stock", value);
    }

    if (modalSave) {
      modalSave.disabled = true;
      modalSave.dataset.originalText = modalSave.innerHTML;
      modalSave.innerHTML = `
        <i class="bi bi-arrow-repeat"></i>
        <span>Saving...</span>
      `;
    }

    try {
      const response = await fetch(inventoryUpdateUrl, {
        method: "POST",
        headers: {
          "X-CSRFToken": getCSRFToken(),
          "X-Requested-With": "XMLHttpRequest"
        },
        body: formData
      });

      let data;

      try {
        data = await response.json();
      } catch {
        throw new Error("Invalid server response.");
      }

      if (!response.ok || !data.success) {
        throw new Error(data.message || "Unable to update stock.");
      }

      const previousStatus = activeProductRow
        ? activeProductRow.dataset.status
        : activeMobileCard?.dataset.status;

      updateTableRow(activeProductRow, data);
      updateMobileCard(activeMobileCard, data);

      if (modalTotal) {
        modalTotal.textContent = data.total;
      }

      updateSummaryCounts(previousStatus, data.status);

      const selectedStatus = stockFilter?.value || "all";

      if (selectedStatus !== "all" && selectedStatus !== data.status) {
        sessionStorage.setItem(
          "inventorySuccessMessage",
          "Stock updated successfully."
        );

        closeStockModal();
        window.location.reload();
        return;
      }

      closeStockModal();

      showInventoryMessage(
        "Stock updated successfully.",
        "success"
      );

    } catch (error) {
      console.error("Inventory update error:", error);

      showInventoryMessage(
        error.message || "Failed to update stock.",
        "error"
      );

    } finally {
      if (modalSave) {
        modalSave.disabled = false;

        modalSave.innerHTML =
          modalSave.dataset.originalText ||
          '<i class="bi bi-check2"></i><span>Save Changes</span>';
      }
    }
  }

  if (modalSave) {
    modalSave.addEventListener("click", saveStock);
  }

  /* =========================================================
     CLOSE EVENTS
  ========================================================= */

  modalClose?.addEventListener("click", closeStockModal);
  modalCancel?.addEventListener("click", closeStockModal);
  modalOverlay?.addEventListener("click", closeStockModal);

  document.addEventListener("keydown", (event) => {
    if (
      event.key === "Escape" &&
      modal?.classList.contains("is-open")
    ) {
      closeStockModal();
    }
  });

  /* =========================================================
     REFRESH
  ========================================================= */

  if (refreshButton) {
    refreshButton.addEventListener("click", () => {
      refreshButton.classList.add("is-loading");
      refreshButton.disabled = true;

      window.location.reload();
    });
  }

  /* =========================================================
     TOAST MESSAGE
  ========================================================= */

  function showInventoryMessage(message, type = "success") {
    const existing = document.querySelector(".inventory-toast");

    if (existing) {
      existing.remove();
    }

    const toast = document.createElement("div");
    toast.className = "inventory-toast";

    if (type === "error") {
      toast.classList.add("inventory-toast-error");
    }

    const icon = document.createElement("i");
    icon.className = type === "error"
      ? "bi bi-x-circle"
      : "bi bi-check-circle";

    const text = document.createElement("span");
    text.textContent = message;

    toast.appendChild(icon);
    toast.appendChild(text);

    document.body.appendChild(toast);

    requestAnimationFrame(() => {
      toast.classList.add("show");
    });

    setTimeout(() => {
      toast.classList.remove("show");

      setTimeout(() => {
        toast.remove();
      }, 250);
    }, 2500);
  }

  /* =========================================================
     TOAST STYLES
  ========================================================= */

  const toastStyle = document.createElement("style");

  toastStyle.textContent = `
    .inventory-toast {
      position: fixed;
      right: 20px;
      bottom: 20px;
      z-index: 10001;
      min-height: 42px;
      max-width: 340px;
      padding: 0 16px;
      display: flex;
      align-items: center;
      gap: 10px;
      border: 1px solid #30394b;
      border-radius: 8px;
      background: #101522;
      color: #e3e9f5;
      font-family: "Manrope", sans-serif;
      font-size: 12px;
      box-shadow: 0 12px 35px rgba(0, 0, 0, 0.4);
      opacity: 0;
      transform: translateY(8px);
      transition: opacity 0.2s ease, transform 0.2s ease;
    }

    .inventory-toast.show {
      opacity: 1;
      transform: translateY(0);
    }

    .inventory-toast i {
      font-size: 15px;
      color: #55aaff;
    }

    .inventory-toast-error i {
      color: #ff7777;
    }

    @media (max-width: 500px) {
      .inventory-toast {
        right: 10px;
        left: 10px;
        bottom: 10px;
        max-width: none;
      }
    }
  `;

  document.head.appendChild(toastStyle);

  /* =========================================================
     RESTORE SUCCESS MESSAGE AFTER RELOAD
  ========================================================= */

  const inventorySuccessMessage = sessionStorage.getItem(
    "inventorySuccessMessage"
  );

  if (inventorySuccessMessage) {
    sessionStorage.removeItem("inventorySuccessMessage");

    showInventoryMessage(
      inventorySuccessMessage,
      "success"
    );
  }

});
