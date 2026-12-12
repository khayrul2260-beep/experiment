(function () {
  "use strict";
  function toast(msg) {
    var t = document.getElementById("toast");
    if (!t) return;
    t.textContent = msg; t.hidden = false;
    setTimeout(function () { t.hidden = true; }, 2600);
  }
  // Mobile menu (storefront + dashboard sidebar)
  var menuBtn = document.getElementById("menuBtn");
  var mobileNav = document.getElementById("mobileNav");
  var sidebar = document.getElementById("sidebar");
  if (menuBtn) {
    menuBtn.addEventListener("click", function () {
      var target = mobileNav || sidebar;
      if (!target) return;
      var isHidden = target.hidden || !target.classList.contains("open");
      if (mobileNav) mobileNav.hidden = !isHidden;
      if (sidebar && !mobileNav) sidebar.classList.toggle("open", isHidden);
      menuBtn.setAttribute("aria-expanded", String(isHidden));
    });
  }
  // Search toggle
  var searchBtn = document.getElementById("searchBtn");
  var searchBar = document.getElementById("searchBar");
  if (searchBtn && searchBar) {
    searchBtn.addEventListener("click", function () {
      searchBar.hidden = !searchBar.hidden;
      var input = searchBar.querySelector("input");
      if (input && !searchBar.hidden) input.focus();
    });
  }
  // Product gallery thumbnails
  document.querySelectorAll(".thumb").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var main = document.getElementById("mainImage");
      if (main) main.src = btn.getAttribute("data-src");
    });
  });
  // Size + quantity stock validation (server re-validates always)
  var qtyInput = document.getElementById("qtyInput");
  var stockMsg = document.getElementById("sizeStockMsg");
  function selectedSize() {
    return document.querySelector('input[name="size_id"]:checked');
  }
  function checkQty() {
    var size = selectedSize();
    if (!size || !qtyInput) return;
    var stock = parseInt(size.getAttribute("data-stock"), 10);
    var qty = parseInt(qtyInput.value, 10) || 1;
    if (stockMsg) {
      stockMsg.textContent = qty > stock ? ("Only " + stock + " available for this size.") : (stock + " in stock");
      stockMsg.style.color = qty > stock ? "#9b2226" : "";
    }
    qtyInput.max = stock;
  }
  document.querySelectorAll('input[name="size_id"]').forEach(function (r) {
    r.addEventListener("change", checkQty);
  });
  if (qtyInput) qtyInput.addEventListener("change", checkQty);
  var addForm = document.getElementById("addToCartForm");
  if (addForm) {
    addForm.addEventListener("submit", function (e) {
      var size = selectedSize();
      if (!size) { e.preventDefault(); toast("Please select a size."); return; }
      var stock = parseInt(size.getAttribute("data-stock"), 10);
      var qty = parseInt(qtyInput.value, 10) || 1;
      if (qty > stock) { e.preventDefault(); toast("Quantity exceeds available stock."); }
    });
  }
  // Size guide toggle
  var guideBtn = document.getElementById("sizeGuideBtn");
  var guide = document.getElementById("sizeGuide");
  if (guideBtn && guide) {
    guideBtn.addEventListener("click", function () { guide.hidden = !guide.hidden; });
  }
  // Quick view modal
  var modal = document.getElementById("quickViewModal");
  var modalContent = document.getElementById("quickViewContent");
  function closeModal() { if (modal) modal.hidden = true; }
  if (modal) {
    modal.querySelectorAll("[data-close]").forEach(function (el) {
      el.addEventListener("click", closeModal);
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") closeModal();
    });
  }
  document.querySelectorAll("[data-quick-view]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var id = btn.getAttribute("data-quick-view");
      fetch("/shop/quick-view/" + id + "/", { headers: { "X-Requested-With": "fetch" } })
        .then(function (r) { return r.json(); })
        .then(function (data) {
          if (modalContent && modal) { modalContent.innerHTML = data.html; modal.hidden = false; }
        })
        .catch(function () { toast("Could not load quick view."); });
    });
  });
  // Wishlist toggle via fetch (progressive enhancement; plain POST works without JS)
  document.querySelectorAll("form.wishlist-form").forEach(function (form) {
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var data = new FormData(form);
      fetch(form.action, {
        method: "POST", body: data,
        headers: { "X-Requested-With": "fetch" }
      }).then(function (r) { return r.json(); })
        .then(function (res) {
          toast(res.action === "added" ? "Added to wishlist" : "Removed from wishlist");
          document.querySelectorAll("[data-wishlist-count]").forEach(function (el) {
            el.textContent = res.wishlist_count ? res.wishlist_count : "";
          });
        }).catch(function () { form.submit(); });
    });
  });
})();

  // Checkout: live delivery-charge estimate by district (display only —
  // the server always recomputes the authoritative charge on submit).
  var deliveryDataEl = document.getElementById("deliveryZonesData");
  var districtSelect = document.querySelector('#checkoutForm [name="district"]');
  if (deliveryDataEl && districtSelect && window.__SAFALOOM_DELIVERY__) {
    var zones = {};
    try { zones = JSON.parse(deliveryDataEl.textContent || "{}"); } catch (e) { zones = {}; }
    var cfg = window.__SAFALOOM_DELIVERY__;
    function updateDeliveryDisplay() {
      var district = (districtSelect.value || "").toLowerCase();
      var charge = zones[district] !== undefined ? zones[district] : cfg.defaultCharge;
      var subtotal = parseFloat(cfg.subtotal) || 0;
      var discount = parseFloat(cfg.discount) || 0;
      var afterDiscount = subtotal - discount;
      var threshold = parseFloat(cfg.freeThreshold);
      var delivery = (!isNaN(threshold) && threshold > 0 && afterDiscount >= threshold) ? 0 : (parseFloat(charge) || 0);
      var total = afterDiscount + delivery;
      var deliveryText = delivery === 0 ? "Free" : "৳" + delivery.toFixed(2).replace(/\.00$/, "");
      var dc = document.getElementById("deliveryChargeText");
      var sd = document.getElementById("summaryDelivery");
      var st = document.getElementById("summaryTotal");
      var btn = document.getElementById("placeOrderBtn");
      if (dc) dc.textContent = deliveryText;
      if (sd) sd.textContent = deliveryText;
      if (st) st.textContent = total.toFixed(2).replace(/\.00$/, "");
      if (btn) btn.textContent = "Place Order — ৳" + total.toFixed(2).replace(/\.00$/, "");
    }
    districtSelect.addEventListener("change", updateDeliveryDisplay);
    updateDeliveryDisplay();
  }
