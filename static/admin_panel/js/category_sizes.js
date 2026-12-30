
document.addEventListener("DOMContentLoaded", function () {

    const sizeToggle = document.getElementById("id_has_sizes");
    const sizesContainer = document.getElementById("categorySizesContainer");
    const sizesList = document.getElementById("categorySizesList");
    const addSizeButton = document.getElementById("addCategorySize");

    if (!sizeToggle || !sizesContainer || !sizesList || !addSizeButton) {
        return;
    }

    function updateSizeInputs() {
        const enabled = sizeToggle.checked;

        sizesContainer.hidden = !enabled;

        sizesList.querySelectorAll('input[name="sizes"]').forEach(input => {
            input.disabled = !enabled;
            input.required = enabled;
        });

        if (enabled && sizesList.children.length === 0) {
            addSizeRow();
        }
    }

    function addSizeRow(value = "") {

        const row = document.createElement("div");
        row.className = "category-size-row";

        const input = document.createElement("input");
        input.type = "text";
        input.name = "sizes";
        input.value = value;
        input.maxLength = 30;
        input.placeholder = "Enter size name";
        input.required = sizeToggle.checked;
        input.disabled = !sizeToggle.checked;

        const removeButton = document.createElement("button");
        removeButton.type = "button";
        removeButton.className = "remove-category-size";
        removeButton.setAttribute("aria-label", "Remove size");
        removeButton.innerHTML = '<i class="bi bi-trash3"></i>';

        row.appendChild(input);
        row.appendChild(removeButton);

        sizesList.appendChild(row);
    }

    addSizeButton.addEventListener("click", function () {
        addSizeRow();
    });

    sizesList.addEventListener("click", function (event) {

        const removeButton = event.target.closest(".remove-category-size");

        if (!removeButton) return;

        removeButton.closest(".category-size-row").remove();
    });

    sizeToggle.addEventListener("change", updateSizeInputs);

    updateSizeInputs();

});
