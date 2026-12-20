
document.addEventListener("DOMContentLoaded", function () {

    const searchInput = document.getElementById("supportSearch");
    const clearButton = document.getElementById("supportSearchClear");
    const searchMessage = document.getElementById("supportSearchMessage");
    const noResults = document.getElementById("supportNoResults");
    const categoryList = document.getElementById("supportCategoryList");

    if (!searchInput || !categoryList) {
        return;
    }

    const categories = Array.from(
        categoryList.querySelectorAll(".support-category-item")
    );

    const generalFaqs = Array.from(
        document.querySelectorAll(".support-faq-item")
    );

    const searchableItems = Array.from(
        document.querySelectorAll(".support-search-item")
    );

    function normalizeText(value) {
        return value
            .toLowerCase()
            .trim()
            .replace(/\s+/g, " ");
    }

    function resetSearch() {

        categories.forEach(function (category) {
            category.hidden = false;
            category.open = false;

            category.querySelectorAll(".support-article-item").forEach(
                function (article) {
                    article.hidden = false;
                }
            );
        });

        searchableItems.forEach(function (item) {
            item.hidden = false;
        });

        generalFaqs.forEach(function (faq) {
            faq.hidden = false;
            faq.open = false;
        });

        if (noResults) {
            noResults.hidden = true;
        }

        if (searchMessage) {
            searchMessage.textContent = "";
        }
    }

    function performSearch() {

        const query = normalizeText(searchInput.value);

        if (!query) {
            resetSearch();
            return;
        }

        let totalMatches = 0;

        categories.forEach(function (category) {

            const categoryTitle = normalizeText(
                category.querySelector(".support-category-heading h3")?.textContent || ""
            );

            const categoryDescription = normalizeText(
                category.querySelector(".support-category-heading p")?.textContent || ""
            );

            const categoryMatches =
                categoryTitle.includes(query) ||
                categoryDescription.includes(query);

            let categoryHasMatch = categoryMatches;

            const articles = Array.from(
                category.querySelectorAll(".support-article-item")
            );

            articles.forEach(function (article) {

                const articleText = normalizeText(article.textContent);

                const articleMatches =
                    categoryMatches || articleText.includes(query);

                article.hidden = !articleMatches;

                if (articleMatches) {
                    categoryHasMatch = true;
                    totalMatches++;
                }

                if (articleMatches && !categoryMatches) {
                    article.open = true;
                } else if (!articleMatches) {
                    article.open = false;
                }

            });

            category.hidden = !categoryHasMatch;
            category.open = categoryHasMatch;

            if (categoryMatches) {
                totalMatches++;
            }

        });

        generalFaqs.forEach(function (faq) {

            const faqMatches = normalizeText(
                faq.textContent
            ).includes(query);

            faq.hidden = !faqMatches;
            faq.open = faqMatches;

            if (faqMatches) {
                totalMatches++;
            }

        });

        if (noResults) {
            noResults.hidden = totalMatches > 0;
        }

        if (searchMessage) {
            searchMessage.textContent = totalMatches > 0
                ? totalMatches + " matching result(s) found."
                : "No matching information found.";
        }

    }

    searchInput.addEventListener("input", performSearch);

    if (clearButton) {

        clearButton.addEventListener("click", function () {

            searchInput.value = "";
            resetSearch();
            searchInput.focus();

        });

    }

    // Escape key clears the search.
    searchInput.addEventListener("keydown", function (event) {

        if (event.key === "Escape") {

            searchInput.value = "";
            resetSearch();

        }

    });

});
