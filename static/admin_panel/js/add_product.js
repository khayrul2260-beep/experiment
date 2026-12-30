document.addEventListener("DOMContentLoaded", function () {


    // =====================================================
    // PRODUCT IMAGE MANAGEMENT
    // Main + Secondary + Gallery
    // =====================================================


    // =====================================================
    // MAIN IMAGE ELEMENTS
    // =====================================================

    const mainImageUpload =
        document.getElementById("mainImageUpload");

    const mainImageInput =
        document.getElementById("mainImageInput");

    const mainUploadContent =
        document.getElementById("mainUploadContent");

    const mainImagePreview =
        document.getElementById("mainImagePreview");


    // =====================================================
    // SECONDARY IMAGE ELEMENTS
    // =====================================================

    const secondaryImageUpload =
        document.getElementById("secondaryImageUpload");

    const secondaryImageInput =
        document.getElementById("secondaryImageInput");

    const secondaryUploadContent =
        document.getElementById("secondaryUploadContent");

    const secondaryImagePreview =
        document.getElementById("secondaryImagePreview");


    // =====================================================
    // GALLERY IMAGE ELEMENTS
    // =====================================================

    const galleryImageUpload =
        document.getElementById("galleryImageUpload");

    const galleryImagesInput =
        document.getElementById("galleryImagesInput");

    const galleryUploadContent =
        document.getElementById("galleryUploadContent");

    const galleryImagesPreview =
        document.getElementById("galleryImagesPreview");

    const galleryImageCount =
        document.getElementById("galleryImageCount");


    // =====================================================
    // SINGLE IMAGE PREVIEW
    // =====================================================

    function showSingleImagePreview(
        input,
        previewContainer,
        uploadContainer,
        uploadContent
    ) {

        if (
            !input ||
            !previewContainer
        ) {
            return;
        }


        const file =
            input.files[0];


        // -------------------------------------------------
        // No image selected
        // -------------------------------------------------

        if (!file) {

            previewContainer.innerHTML = "";

            previewContainer.classList.remove(
                "active"
            );

            if (uploadContainer) {

                uploadContainer.classList.remove(
                    "has-image"
                );

            }

            if (uploadContent) {

                uploadContent.style.display =
                    "flex";

            }

            return;
        }


        // -------------------------------------------------
        // Validate image
        // -------------------------------------------------

        if (
            !file.type.startsWith("image/")
        ) {

            alert(
                "Please select a valid image file."
            );

            input.value = "";

            return;
        }


        // -------------------------------------------------
        // FileReader
        // -------------------------------------------------

        const reader =
            new FileReader();


        reader.onload =
            function (event) {

                previewContainer.innerHTML = "";


                // -----------------------------------------
                // Image
                // -----------------------------------------

                const image =
                    document.createElement("img");

                image.src =
                    event.target.result;

                image.alt =
                    file.name;


                // -----------------------------------------
                // Remove button
                // -----------------------------------------

                const removeButton =
                    document.createElement("button");

                removeButton.type =
                    "button";

                removeButton.className =
                    "single-image-remove";

                removeButton.setAttribute(
                    "aria-label",
                    "Remove image"
                );

                removeButton.innerHTML =
                    '<i class="bi bi-x"></i>';


                // -----------------------------------------
                // Remove image
                // -----------------------------------------

                removeButton.addEventListener(
                    "click",
                    function (event) {

                        event.preventDefault();

                        event.stopPropagation();

                        input.value = "";

                        previewContainer.innerHTML = "";

                        previewContainer.classList.remove(
                            "active"
                        );

                        if (uploadContainer) {

                            uploadContainer.classList.remove(
                                "has-image"
                            );

                        }

                        if (uploadContent) {

                            uploadContent.style.display =
                                "flex";

                        }

                    }
                );


                // -----------------------------------------
                // Add image
                // -----------------------------------------

                previewContainer.appendChild(
                    image
                );


                // -----------------------------------------
                // Add remove button
                // -----------------------------------------

                previewContainer.appendChild(
                    removeButton
                );


                // -----------------------------------------
                // Show preview
                // -----------------------------------------

                previewContainer.classList.add(
                    "active"
                );


                if (uploadContainer) {

                    uploadContainer.classList.add(
                        "has-image"
                    );

                }


                if (uploadContent) {

                    uploadContent.style.display =
                        "none";

                }

            };


        reader.readAsDataURL(file);

    }


    // =====================================================
    // MAIN IMAGE
    // =====================================================

    if (
        mainImageInput &&
        mainImagePreview
    ) {

        mainImageInput.addEventListener(
            "change",
            function () {

                showSingleImagePreview(
                    mainImageInput,
                    mainImagePreview,
                    mainImageUpload,
                    mainUploadContent
                );

            }
        );

    }


    // =====================================================
    // SECONDARY IMAGE
    // =====================================================

    if (
        secondaryImageInput &&
        secondaryImagePreview
    ) {

        secondaryImageInput.addEventListener(
            "change",
            function () {

                showSingleImagePreview(
                    secondaryImageInput,
                    secondaryImagePreview,
                    secondaryImageUpload,
                    secondaryUploadContent
                );

            }
        );

    }


    // =====================================================
    // GALLERY IMAGE SELECTION
    // =====================================================

    if (
        galleryImagesInput &&
        galleryImagesPreview
    ) {

        galleryImagesInput.addEventListener(
            "change",
            function () {

                const files =
                    Array.from(
                        this.files
                    );

                showGalleryImagePreview(
                    files
                );

            }
        );

    }


    // =====================================================
    // SHOW GALLERY IMAGE PREVIEW
    // =====================================================

    function showGalleryImagePreview(
        files
    ) {

        if (!galleryImagesPreview) {
            return;
        }


        // -------------------------------------------------
        // Clear previous preview
        // -------------------------------------------------

        galleryImagesPreview.innerHTML = "";


        // -------------------------------------------------
        // No images
        // -------------------------------------------------

        if (!files.length) {

            if (galleryImageCount) {

                galleryImageCount.textContent =
                    "No gallery images selected.";

            }

            return;
        }


        // -------------------------------------------------
        // Update image count
        // -------------------------------------------------

        if (galleryImageCount) {

            galleryImageCount.textContent =
                `${files.length} image${
                    files.length > 1
                        ? "s"
                        : ""
                } selected.`;

        }


        // -------------------------------------------------
        // Create previews
        // -------------------------------------------------

        files.forEach(
            function (file, index) {

                // -----------------------------------------
                // Skip invalid files
                // -----------------------------------------

                if (
                    !file.type.startsWith("image/")
                ) {

                    return;

                }


                // -----------------------------------------
                // FileReader
                // -----------------------------------------

                const reader =
                    new FileReader();


                reader.onload =
                    function (event) {


                        // ---------------------------------
                        // Preview item
                        // ---------------------------------

                        const previewItem =
                            document.createElement(
                                "div"
                            );

                        previewItem.className =
                            "product-image-preview-item";


                        // ---------------------------------
                        // Image
                        // ---------------------------------

                        const image =
                            document.createElement(
                                "img"
                            );

                        image.src =
                            event.target.result;

                        image.alt =
                            file.name;


                        // ---------------------------------
                        // Remove button
                        // ---------------------------------

                        const removeButton =
                            document.createElement(
                                "button"
                            );

                        removeButton.type =
                            "button";

                        removeButton.className =
                            "remove-product-image";

                        removeButton.setAttribute(
                            "aria-label",
                            "Remove gallery image"
                        );

                        removeButton.innerHTML =
                            '<i class="bi bi-x"></i>';


                        // ---------------------------------
                        // Remove gallery image
                        // ---------------------------------

                        removeButton.addEventListener(
                            "click",
                            function (event) {

                                event.preventDefault();

                                event.stopPropagation();

                                removeGalleryImage(
                                    index
                                );

                            }
                        );


                        // ---------------------------------
                        // Build preview
                        // ---------------------------------

                        previewItem.appendChild(
                            image
                        );

                        previewItem.appendChild(
                            removeButton
                        );


                        // ---------------------------------
                        // Add preview to grid
                        // ---------------------------------

                        galleryImagesPreview.appendChild(
                            previewItem
                        );

                    };


                // -----------------------------------------
                // Read image
                // -----------------------------------------

                reader.readAsDataURL(file);

            }
        );

    }


    // =====================================================
    // REMOVE GALLERY IMAGE
    // =====================================================

    function removeGalleryImage(
        index
    ) {

        if (!galleryImagesInput) {
            return;
        }


        // -------------------------------------------------
        // Get current files
        // -------------------------------------------------

        const files =
            Array.from(
                galleryImagesInput.files
            );


        // -------------------------------------------------
        // Validate index
        // -------------------------------------------------

        if (
            index < 0 ||
            index >= files.length
        ) {
            return;
        }


        // -------------------------------------------------
        // Remove selected file
        // -------------------------------------------------

        files.splice(
            index,
            1
        );


        // -------------------------------------------------
        // Create DataTransfer
        // -------------------------------------------------

        const dataTransfer =
            new DataTransfer();


        // -------------------------------------------------
        // Add remaining files
        // -------------------------------------------------

        files.forEach(
            function (file) {

                dataTransfer.items.add(
                    file
                );

            }
        );


        // -------------------------------------------------
        // Update input
        // -------------------------------------------------

        galleryImagesInput.files =
            dataTransfer.files;


        // -------------------------------------------------
        // Update preview
        // -------------------------------------------------

        showGalleryImagePreview(
            files
        );

    }


    // =====================================================
    // CATEGORY BASED SIZE & STOCK MANAGEMENT
    // =====================================================

    const categorySelect = document.getElementById("category");
    const sizeInventorySection = document.getElementById("sizeInventorySection");
    const sizeInventoryGrid = document.getElementById("sizeInventoryGrid");
    const generalStockSection = document.getElementById("generalStockSection");
    const generalStockInput = document.getElementById("ProductStock");
    const totalStockElement = document.getElementById("totalStock");

    const categorySizes = JSON.parse(
        document.getElementById("categorySizesData").textContent
    );

    function updateTotalStock() {

        let total = 0;

        document.querySelectorAll(".size-stock-input").forEach(input => {
            if (!input.disabled) {
                total += parseInt(input.value, 10) || 0;
            }
        });

        if (totalStockElement) {
            totalStockElement.textContent = total;
        }
    }

    function renderCategorySizes() {

        const selectedOption = categorySelect.selectedOptions[0];

        sizeInventoryGrid.innerHTML = "";

        if (!selectedOption || !selectedOption.value) {
            sizeInventorySection.hidden = true;
            generalStockSection.hidden = true;
            generalStockInput.required = false;
            return;
        }

        const hasSizes = selectedOption.dataset.hasSizes === "true";

        if (hasSizes) {

            sizeInventorySection.hidden = false;
            generalStockSection.hidden = true;
            generalStockInput.required = false;

            const sizes = categorySizes[selectedOption.value] || [];

            sizes.forEach(size => {

                const row = document.createElement("div");
                row.className = "size-stock-row";

                const label = document.createElement("label");
                label.className = "size-checkbox";

                const checkbox = document.createElement("input");
                checkbox.type = "checkbox";
                checkbox.name = "size_ids";
                checkbox.value = size.id;
                checkbox.className = "size-toggle";

                const span = document.createElement("span");
                span.textContent = size.name;

                label.appendChild(checkbox);
                label.appendChild(span);

                const stockInput = document.createElement("input");
                stockInput.type = "number";
                stockInput.name = `stock_${size.id}`;
                stockInput.min = "0";
                stockInput.value = "0";
                stockInput.placeholder = "Stock";
                stockInput.className = "size-stock-input";
                stockInput.disabled = true;

                checkbox.addEventListener("change", function () {
                    stockInput.disabled = !this.checked;

                    if (!this.checked) {
                        stockInput.value = "0";
                    }

                    updateTotalStock();
                });

                stockInput.addEventListener("input", updateTotalStock);

                row.appendChild(label);
                row.appendChild(stockInput);

                sizeInventoryGrid.appendChild(row);
            });

        } else {

            sizeInventorySection.hidden = true;
            generalStockSection.hidden = false;
            generalStockInput.required = true;
        }

        updateTotalStock();
    }

    categorySelect.addEventListener("change", renderCategorySizes);

    renderCategorySizes();

    // =====================================================
    // PRODUCT FORM VALIDATION
    // =====================================================

    const productForm = document.getElementById("productForm");

    productForm.addEventListener("submit", function (event) {

        const selectedOption = categorySelect.selectedOptions[0];

        if (!selectedOption || !selectedOption.value) {
            event.preventDefault();
            alert("Please select a category.");
            categorySelect.focus();
            return;
        }

        const hasSizes = selectedOption.dataset.hasSizes === "true";

        if (hasSizes) {

            const selectedSizes = document.querySelectorAll(
                '.size-toggle:checked'
            );

            if (selectedSizes.length === 0) {
                event.preventDefault();
                alert("Please select at least one size.");
            }
        }

    });
});