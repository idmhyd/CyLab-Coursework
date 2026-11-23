// Only local loading feedback; all NVD requests are made by Django.
const searchForm = document.querySelector("[data-explorer-search]");
if (searchForm) {
    const loading = searchForm.querySelector("[data-loading]");
    const button = searchForm.querySelector("button[type=submit]");
    searchForm.addEventListener("submit", () => {
        loading.hidden = false;
        button.disabled = true;
        button.textContent = "Searching…";
        document.getElementById("explorer-results").setAttribute("aria-busy", "true");
    });
    window.addEventListener("pageshow", () => {
        loading.hidden = true;
        button.disabled = false;
        button.textContent = "Search vulnerabilities →";
        document.getElementById("explorer-results").removeAttribute("aria-busy");
    });
}
