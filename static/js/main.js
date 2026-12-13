(function () {
  "use strict";
  // -------------------- Global Toast System --------------------
  // Types: success, error, warning, info.
  // Auto-dismiss after ~2s (important toasts stay until dismissed).
  // Dedupe by message text. Stacked, close button, screen-reader friendly.
  var TOAST_TTL_MS = 2000;
  var toastQueue = [];
  var shownMessages = new Set(); // dedupe

  var TYPE_STYLE = {
    success: { bg: "#065f46", fg: "#ecfdf5", border: "#10b981" },
    error:   { bg: "#7f1d1d", fg: "#fef2f2", border: "#ef4444" },
    warning: { bg: "#713f12", fg: "#fffbeb", border: "#f59e0b" },
    info:    { bg: "#0f172a", fg: "#f8fafc", border: "#38bdf8" },
  };

  function createToast(msg, type, important) {
    var style = TYPE_STYLE[type] || TYPE_STYLE.info;
    var wrapper = document.createElement("div");
    wrapper.className = "toast toast-" + type;
    wrapper.setAttribute("role", "alert");
    wrapper.setAttribute("aria-live", "polite");
    wrapper.style.background = style.bg;
    wrapper.style.color = style.fg;
    wrapper.style.border = "1px solid " + style.border;

    var text = document.createElement("span");
    text.textContent = msg;
    wrapper.appendChild(text);

    var close = document.createElement("button");
    close.type = "button";
    close.className = "toast-close";
    close.setAttribute("aria-label", "Dismiss");
    close.innerHTML = "&times;";
    close.style.background = "none";
    close.style.border = "none";
    close.style.color = style.fg;
    close.style.fontSize = "1.25rem";
    close.style.lineHeight = "1";
    close.style.padding = "0 0.4rem";
    close.style.marginLeft = "0.75rem";
    close.style.cursor = "pointer";
    close.onclick = function () { dismissToast(wrapper); };
    wrapper.appendChild(close);

    var timer = null;
    if (!important) {
      timer = setTimeout(function () { dismissToast(wrapper); }, TOAST_TTL_MS);
    }

    wrapper._timer = timer;
    return wrapper;
  }

  function dismissToast(el) {
    if (el._timer) { clearTimeout(el._timer); el._timer = null; }
    var msg = el.querySelector("span");
    if (msg) shownMessages.delete(msg.textContent);
    el.style.opacity = "0";
    el.style.transition = "opacity 0.25s ease";
    setTimeout(function () {
      if (el.parentNode) el.parentNode.removeChild(el);
      updateContainerVisibility();
    }, 250);
  }

  function updateContainerVisibility() {
    var container = document.getElementById("toastContainer");
    if (!container) return;
    container.hidden = toastQueue.length === 0;
  }

  function toast(msg, type, important) {
    if (!msg) return;
    if (shownMessages.has(msg)) return; // dedupe
    shownMessages.add(msg);

    var container = document.getElementById("toastContainer");
    if (!container) return;

    var el = createToast(msg, type, important);
    toastQueue.push(el);
    container.appendChild(el);
    container.hidden = false;

    // Animate in
    el.style.opacity = "0";
    el.style.transform = "translateY(10px)";
    el.style.transition = "opacity 0.25s ease, transform 0.25s ease";
    requestAnimationFrame(function () {
      el.style.opacity = "1";
      el.style.transform = "translateY(0)";
    });
  }

  // -------------------- Django Messages → Toasts --------------------
  function initDjangoMessages() {
    var dataEl = document.getElementById("djangoMessagesData");
    if (!dataEl) return;
    var messages = [];
    try { messages = JSON.parse(dataEl.textContent || "[]"); } catch (e) { return; }
    messages.forEach(function (item) {
      var level = (item.level || "info").toLowerCase();
      var type = "info";
      if (level === "success") type = "success";
      else if (level === "error") type = "error";
      else if (level === "warning") type = "warning";
      toast(item.message, type);
    });
    // Remove the script tag so it isn't re-processed
    dataEl.parentNode.removeChild(dataEl);
  }

  initDjangoMessages();

  // -------------------- Navbar scroll effect (legacy) --------------------
  var navbarEl = document.getElementById("nafiNavbar");
  if (navbarEl) {
    function handleNavbarScroll() {
      if (window.scrollY > 30) {
        navbarEl.classList.add("navbar-scrolled");
      } else {
        navbarEl.classList.remove("navbar-scrolled");
      }
    }
    window.addEventListener("scroll", handleNavbarScroll, { passive: true });
    handleNavbarScroll();
  }

  // -------------------- Mobile menu (legacy pattern with overlay) --------------------
  var menuBtn = document.getElementById("menuBtn");
  var mobileNav = document.getElementById("mobileNav");
  var mobileMenu = document.getElementById("nafiMobileMenu");
  var mobileOverlay = document.getElementById("nafiMobileOverlay");
  var mobileClose = document.getElementById("nafiMobileClose");
  var sidebar = document.getElementById("sidebar");

  function openMobileMenu() {
    if (mobileMenu) {
      mobileMenu.classList.add("mobile-open");
      mobileMenu.setAttribute("aria-hidden", "false");
    }
    if (mobileOverlay) {
      mobileOverlay.classList.add("mobile-open");
    }
    document.body.classList.add("nafi-menu-open");
    if (menuBtn) menuBtn.setAttribute("aria-expanded", "true");
  }

  function closeMobileMenu() {
    if (mobileMenu) {
      mobileMenu.classList.remove("mobile-open");
      mobileMenu.setAttribute("aria-hidden", "true");
    }
    if (mobileOverlay) {
      mobileOverlay.classList.remove("mobile-open");
    }
    document.body.classList.remove("nafi-menu-open");
    if (menuBtn) menuBtn.setAttribute("aria-expanded", "false");
    // Close mobile dropdowns
    document.querySelectorAll(".mobile-nav-dropdown.dropdown-open").forEach(function (d) {
      d.classList.remove("dropdown-open");
      var t = d.querySelector(".mobile-dropdown-trigger");
      if (t) t.setAttribute("aria-expanded", "false");
    });
  }

  if (menuBtn) {
    menuBtn.addEventListener("click", function () {
      var isOpen = mobileMenu && mobileMenu.classList.contains("mobile-open");
      if (isOpen) closeMobileMenu(); else openMobileMenu();
    });
  }
  if (mobileClose) {
    mobileClose.addEventListener("click", closeMobileMenu);
  }
  if (mobileOverlay) {
    mobileOverlay.addEventListener("click", closeMobileMenu);
  }
  // Close mobile menu on resize to desktop
  window.addEventListener("resize", function () {
    if (window.innerWidth > 991) closeMobileMenu();
  });
  // ESC key closes dropdowns and mobile menu
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") {
      // Close desktop dropdowns
      document.querySelectorAll(".nav-dropdown.dropdown-open").forEach(function (d) {
        d.classList.remove("dropdown-open");
        var t = d.querySelector(".dropdown-trigger");
        if (t) t.setAttribute("aria-expanded", "false");
      });
      closeMobileMenu();
    }
  });

  // Search toggle
  var searchBtn = document.getElementById("searchBtn");
  var searchBar = document.getElementById("searchBar");
  if (searchBtn && searchBar) {
    searchBtn.addEventListener("click", function () {
      searchBar.hidden = !searchBar.hidden;
      searchBtn.setAttribute("aria-expanded", String(!searchBar.hidden));
      var input = searchBar.querySelector("input");
      if (input && !searchBar.hidden) input.focus();
    });
  }
  // Product gallery thumbnails
  document.querySelectorAll(".thumb").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var main = document.getElementById("mainImage");
      if (main) main.src = btn.getAttribute("data-src");
      document.querySelectorAll(".thumb").forEach(function (t) { t.classList.remove("active"); });
      btn.classList.add("active");
    });
  });
  // Size + quantity stock validation (server re-validates always)
  // Product gallery thumbnails (legacy pattern)
  document.querySelectorAll(".product-image-thumbnail").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var main = document.getElementById("productMainImage");
      if (main) main.src = btn.getAttribute("data-src");
      document.querySelectorAll(".product-image-thumbnail").forEach(function (t) { t.classList.remove("active"); });
      btn.classList.add("active");
    });
  });

  // Product detail: size selection, quantity, add to cart / buy now (legacy pattern)
  var sizeError = document.getElementById("sizeError");
  var quantityValue = document.getElementById("quantityValue");
  var addToCartBtn = document.getElementById("addToCartBtn");
  var buyNowBtn = document.getElementById("buyNowBtn");
  var addToCartForm = document.getElementById("addToCartForm");
  var buyNowForm = document.getElementById("buyNowForm");

  var selectedSizeId = null;
  var quantity = 1;

  // Size button selection
  document.querySelectorAll(".size-btn:not([disabled])").forEach(function (btn) {
    btn.addEventListener("click", function () {
      document.querySelectorAll(".size-btn").forEach(function (b) { b.classList.remove("selected"); });
      btn.classList.add("selected");
      selectedSizeId = btn.getAttribute("data-size-id");
      if (sizeError) sizeError.style.display = "none";
    });
  });

  // Quantity controls
  var minusBtn = document.getElementById("quantityMinus");
  var plusBtn = document.getElementById("quantityPlus");
  if (minusBtn && quantityValue) {
    minusBtn.addEventListener("click", function () {
      if (quantity > 1) {
        quantity--;
        quantityValue.textContent = quantity;
      }
    });
  }
  if (plusBtn && quantityValue) {
    plusBtn.addEventListener("click", function () {
      var maxStock = 99;
      var selectedBtn = document.querySelector(".size-btn.selected");
      if (selectedBtn) {
        var stock = parseInt(selectedBtn.getAttribute("data-stock"), 10);
        if (!isNaN(stock) && stock > 0) maxStock = stock;
      }
      if (quantity < maxStock) {
        quantity++;
        quantityValue.textContent = quantity;
      }
    });
  }

  function submitPurchase(formId) {
    if (!selectedSizeId) {
      if (sizeError) sizeError.style.display = "block";
      return;
    }
    var sizeInput = document.getElementById(formId === "addToCartForm" ? "selectedSizeId" : "buyNowSizeId");
    var qtyInput = document.getElementById(formId === "addToCartForm" ? "selectedQuantity" : "buyNowQuantity");
    if (sizeInput) sizeInput.value = selectedSizeId;
    if (qtyInput) qtyInput.value = quantity;
    var form = document.getElementById(formId);
    if (form) form.submit();
  }

  if (addToCartBtn) {
    addToCartBtn.addEventListener("click", function () { submitPurchase("addToCartForm"); });
  }
  if (buyNowBtn) {
    buyNowBtn.addEventListener("click", function () { submitPurchase("buyNowForm"); });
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

(function () {
  "use strict";
  // SHOP dropdown (desktop) — closes other dropdowns like legacy
  var dropdowns = document.querySelectorAll(".nav-dropdown");
  dropdowns.forEach(function (dropWrap) {
    var dropBtn = dropWrap.querySelector(".dropdown-trigger");
    if (!dropBtn) return;
    function setDrop(open) {
      dropWrap.classList.toggle("dropdown-open", open);
      dropBtn.setAttribute("aria-expanded", open ? "true" : "false");
      // Rotate arrow
      var arrow = dropBtn.querySelector(".svg-icon");
      if (arrow) arrow.style.transform = open ? "rotate(180deg)" : "";
    }
    dropBtn.addEventListener("click", function (e) {
      e.stopPropagation();
      // Close all other dropdowns
      dropdowns.forEach(function (other) {
        if (other !== dropWrap) {
          other.classList.remove("dropdown-open");
          var ot = other.querySelector(".dropdown-trigger");
          if (ot) {
            ot.setAttribute("aria-expanded", "false");
            var oa = ot.querySelector(".svg-icon");
            if (oa) oa.style.transform = "";
          }
        }
      });
      setDrop(!dropWrap.classList.contains("dropdown-open"));
    });
    document.addEventListener("click", function (e) {
      if (!dropWrap.contains(e.target)) {
        dropWrap.classList.remove("dropdown-open");
        dropBtn.setAttribute("aria-expanded", "false");
        var arrow = dropBtn.querySelector(".svg-icon");
        if (arrow) arrow.style.transform = "";
      }
    });
    // Desktop hover intent mirrors legacy behaviour without hiding keyboard use.
    if (window.matchMedia("(hover:hover)").matches) {
      dropWrap.addEventListener("mouseenter", function () { setDrop(true); });
      dropWrap.addEventListener("mouseleave", function () { setDrop(false); });
    }
  });
  // Mobile SHOP sub-navigation (simple mobile-nav)
  var mBtn = document.getElementById("mobileShopBtn");
  var mSub = document.getElementById("mobileShopSub");
  if (mBtn && mSub) {
    mBtn.addEventListener("click", function () {
      mSub.hidden = !mSub.hidden;
      mBtn.setAttribute("aria-expanded", String(!mSub.hidden));
    });
  }
  // Mobile side-menu dropdown (legacy pattern)
  document.querySelectorAll(".mobile-nav-dropdown").forEach(function (dropWrap) {
    var dropBtn = dropWrap.querySelector(".mobile-dropdown-trigger");
    if (!dropBtn) return;
    dropBtn.addEventListener("click", function (e) {
      e.stopPropagation();
      document.querySelectorAll(".mobile-nav-dropdown").forEach(function (other) {
        if (other !== dropWrap) other.classList.remove("dropdown-open");
        var ot = other.querySelector(".mobile-dropdown-trigger");
        if (ot) {
          ot.setAttribute("aria-expanded", "false");
          var oa = ot.querySelector(".svg-icon");
          if (oa) oa.style.transform = "";
        }
      });
      var isOpen = dropWrap.classList.toggle("dropdown-open");
      dropBtn.setAttribute("aria-expanded", isOpen ? "true" : "false");
      // Rotate arrow
      var arrow = dropBtn.querySelector(".svg-icon");
      if (arrow) arrow.style.transform = isOpen ? "rotate(180deg)" : "";
    });
  });
  // Hero slider (auto + arrows + dots; paused on hover/focus/reduced-motion)
  var slider = document.getElementById("heroSlider");
  if (slider) {
    var slides = Array.prototype.slice.call(slider.querySelectorAll("[data-hero-slide]"));
    var dots = Array.prototype.slice.call(slider.querySelectorAll("[data-hero-dot]"));
    if (slides.length > 1) {
      var idx = 0, timer = null;
      var reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      function show(n) {
        idx = (n + slides.length) % slides.length;
        slides.forEach(function (el, i) { el.classList.toggle("active", i === idx); });
        dots.forEach(function (el, i) { el.classList.toggle("active", i === idx); });
      }
      function start() { if (!reduced) { stop(); timer = setInterval(function () { show(idx + 1); }, 5000); } }
      function stop() { if (timer) { clearInterval(timer); timer = null; } }
      var prev = slider.querySelector("[data-hero-prev]");
      var next = slider.querySelector("[data-hero-next]");
      if (prev) prev.addEventListener("click", function () { show(idx - 1); start(); });
      if (next) next.addEventListener("click", function () { show(idx + 1); start(); });
      dots.forEach(function (d) {
        d.addEventListener("click", function () { show(parseInt(d.getAttribute("data-hero-dot"), 10) || 0); start(); });
      });
      slider.addEventListener("mouseenter", stop);
      slider.addEventListener("mouseleave", start);
      slider.addEventListener("focusin", stop);
      slider.addEventListener("focusout", start);
      show(0); start();
    }
  }
  // Dashboard sidebar collapse (desktop) + persisted preference
  var collapseBtn = document.getElementById("sidebarCollapseBtn");
  if (collapseBtn && document.body.classList.contains("dash-body")) {
    try { if (localStorage.getItem("safaloom-dash-collapsed") === "1") { document.body.classList.add("collapsed"); collapseBtn.setAttribute("aria-expanded", "false"); } } catch (e) {}
    collapseBtn.addEventListener("click", function () {
      var now = document.body.classList.toggle("collapsed");
      collapseBtn.setAttribute("aria-expanded", now ? "false" : "true");
      try { localStorage.setItem("safaloom-dash-collapsed", now ? "1" : "0"); } catch (e) {}
    });
  }
  // Close mobile drawer after navigating via a link (single-page feel on same tab)
  var mobileNav = document.getElementById("mobileNav");
  var menuBtn = document.getElementById("menuBtn");
  if (mobileNav && menuBtn) {
    mobileNav.querySelectorAll("a").forEach(function (a) {
      a.addEventListener("click", function () {
        mobileNav.hidden = true; menuBtn.setAttribute("aria-expanded", "false");
      });
    });
  }
})();

(function () {
  "use strict";
  var form = document.getElementById("checkoutForm");
  if (!form) return;
  var divisionSel = form.querySelector('[name="division"]');
  var districtSel = form.querySelector('[name="district"]');
  var areaSel = form.querySelector('[name="local_area"]');
  if (!districtSel || !areaSel) return;

  function fill(sel, items, label) {
    if (!sel) return;
    var cur = sel.value;
    sel.innerHTML = "";
    var ph = document.createElement("option");
    ph.value = ""; ph.textContent = label; sel.appendChild(ph);
    items.forEach(function (it) {
      var o = document.createElement("option");
      o.value = it.id;        // "u:<pk>" or "l:<pk>" from the API
      o.textContent = it.name;
      if (it.district_id) o.setAttribute("data-district", it.district_id);
      sel.appendChild(o);
    });
    if (cur) sel.value = cur;
  }

  function resetDependent() {
    districtSel.value = "";
    fill(areaSel, [], "Select local area / upazila");
    areaSel.disabled = true;
  }

  if (divisionSel) {
    divisionSel.addEventListener("change", function () {
      resetDependent();
      if (!divisionSel.value) return;
      fetch("/locations/districts/?division=" + encodeURIComponent(divisionSel.value))
        .then(function (r) { return r.json(); })
        .then(function (data) {
          fill(districtSel, (data.districts || []), "Select district");
          districtSel.disabled = !(data.districts || []).length;
          districtSel.dispatchEvent(new Event("change"));
        }).catch(function () {});
    });
  }

  districtSel.addEventListener("change", function () {
    fill(areaSel, [], "Select local area / upazila");
    areaSel.disabled = true;
    if (!districtSel.value) return;
    fetch("/locations/areas/?district=" + encodeURIComponent(districtSel.value))
      .then(function (r) { return r.json(); })
      .then(function (data) {
        fill(areaSel, (data.areas || []), "Select local area / upazila");
        areaSel.disabled = !(data.areas || []).length;
      }).catch(function () {});
  });

  resetDependent();
})();

(function () {
  "use strict";
  // Checkout: restore an authenticated customer's saved address into the
  // dependent dropdowns (Division → District → Local Area / Upazila).
  // The chain waits for each async fetch to complete before setting the next
  // value, so a saved selection is never overwritten by an in-flight load.
  var form = document.getElementById("checkoutForm");
  if (!form) return;
  var dataEl = document.getElementById("checkoutAutofillData");
  if (!dataEl) return;
  var autofill = {};
  try { autofill = JSON.parse(dataEl.textContent || "{}"); } catch (e) { return; }
  if (!autofill.source) return;

  var divisionSel = form.querySelector('[name="division"]');
  var districtSel = form.querySelector('[name="district"]');
  var areaSel = form.querySelector('[name="local_area"]');
  if (!divisionSel || !districtSel || !areaSel) return;

  // Abort restoration if the customer manually interacts with any dropdown.
  var userInteracted = false;
  [divisionSel, districtSel, areaSel].forEach(function (sel) {
    sel.addEventListener("change", function () { userInteracted = true; });
    sel.addEventListener("click", function () { userInteracted = true; });
  });

  // Wait up to `timeoutMs` for a select to have options beyond its placeholder.
  function optionsReady(sel, timeoutMs) {
    return new Promise(function (resolve) {
      var start = Date.now();
      function check() {
        if (userInteracted) { resolve("user"); return; }
        if (sel.options.length > 1) { resolve(true); return; }
        if (Date.now() - start > timeoutMs) { resolve(false); return; }
        setTimeout(check, 40);
      }
      check();
    });
  }

  function showRestorationNotice(msg) {
    var el = document.getElementById("autofillNotice");
    if (!el) {
      el = document.createElement("p");
      el.id = "autofillNotice";
      el.style.marginTop = "10px";
      el.style.padding = "8px";
      el.style.background = "#fdecea";
      el.style.color = "#9b2226";
      el.style.border = "1px solid #fecaca";
      el.style.borderRadius = "4px";
      el.style.fontSize = "0.9rem";
      var firstLabel = form.querySelector("label");
      if (firstLabel && firstLabel.parentNode) {
        firstLabel.parentNode.insertBefore(el, firstLabel.parentNode.firstChild);
      }
    }
    el.textContent = msg;
    el.hidden = false;
  }

  function restoreChain() {
    if (userInteracted) return;
    if (autofill.division_id) {
      divisionSel.value = autofill.division_id;
    }
    // Step 1: division → load districts
    divisionSel.dispatchEvent(new Event("change"));
    optionsReady(districtSel, 3000).then(function (ready) {
      if (ready === "user" || !ready) return;
      if (autofill.district_id) {
        districtSel.value = autofill.district_id;
      }
      // Step 2: district → load areas
      districtSel.dispatchEvent(new Event("change"));
      return optionsReady(areaSel, 3000);
    }).then(function (ready) {
      if (ready === "user" || !ready) {
        if (!ready) {
          showRestorationNotice("Saved address partially loaded — please check your district and local area selections.");
        }
        return;
      }
      if (autofill.local_area) {
        var found = Array.from(areaSel.options).some(function (o) { return o.value === autofill.local_area; });
        if (found) {
          areaSel.value = autofill.local_area;
        } else {
          showRestorationNotice("Saved local area is no longer available — please select a valid one.");
        }
      }
    }).catch(function () {
      showRestorationNotice("Could not restore saved address — please select your delivery details manually.");
    });
  }

  restoreChain();
})();

(function () {
  "use strict";
  var input = document.getElementById("searchInput");
  var box = document.getElementById("searchSuggest");
  if (!input || !box) return;
  var timer = null;
  input.addEventListener("input", function () {
    var q = input.value.trim();
    clearTimeout(timer);
    if (q.length < 2) { box.hidden = true; box.innerHTML = ""; return; }
    timer = setTimeout(function () {
      fetch("/shop/suggest/?q=" + encodeURIComponent(q))
        .then(function (r) { return r.json(); })
        .then(function (data) {
          var items = data.suggestions || [];
          if (!items.length) { box.hidden = true; box.innerHTML = ""; return; }
          box.innerHTML = "";
          items.forEach(function (it) {
            var a = document.createElement("a");
            a.href = it.url;
            a.textContent = it.name + (it.brand ? " — " + it.brand : "") + " · ৳" + it.price;
            box.appendChild(a);
          });
          box.hidden = false;
        })
        .catch(function () {});
    }, 180);
  });
  document.addEventListener("click", function (e) {
    if (!box.contains(e.target) && e.target !== input) box.hidden = true;
  });
})();

// Password visibility toggle (login / register forms)
(function () {
  "use strict";
  document.querySelectorAll(".password-toggle").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var form = btn.closest("form");
      if (!form) return;
      var id = btn.getAttribute("aria-controls") ||
        (btn.id && btn.id.replace("Toggle", "")) ||
        "";
      var input = id ? form.querySelector("#" + id) : null;
      if (!input) {
        // Fallback: toggle the nearest password input in the same field wrapper
        input = btn.closest(".password-wrap").querySelector('input[type="password"],input[type="text"]');
      }
      if (!input) return;
      var isPassword = input.type === "password";
      input.type = isPassword ? "text" : "password";
      btn.setAttribute("aria-pressed", isPassword ? "true" : "false");
      btn.textContent = isPassword ? "&#x1F589;" : "&#x1F441;";
    });
  });
})();