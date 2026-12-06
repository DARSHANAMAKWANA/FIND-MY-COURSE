document.addEventListener("DOMContentLoaded", () => {
  const searchForm = document.getElementById("searchForm");
  const keywordInput = document.getElementById("keywordInput");
  const searchBtn = document.getElementById("searchBtn");
  const resultsGrid = document.getElementById("resultsGrid");
  const resultsSummary = document.getElementById("resultsSummary");
  const cacheBadge = document.getElementById("cacheBadge");
  const alertContainer = document.getElementById("alertContainer");
  const loadingIndicator = document.getElementById("loadingIndicator");
  const providerStatusBar = document.getElementById("providerStatusBar");

  const compareBar = document.getElementById("compareBar");
  const compareCountText = document.getElementById("compareCountText");
  const openCompareBtn = document.getElementById("openCompareBtn");
  const clearCompareBtn = document.getElementById("clearCompareBtn");

  const detailModal = new bootstrap.Modal(document.getElementById("courseDetailModal"));
  const compareModal = new bootstrap.Modal(document.getElementById("compareModal"));

  let currentCourses = [];
  const selectedForCompare = new Map();

  function escapeHtml(value) {
    if (value === null || value === undefined) return "";
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function showAlert(message, variant = "warning") {
    alertContainer.innerHTML = `<div class="alert alert-${variant} mb-0" role="alert">${escapeHtml(message)}</div>`;
    alertContainer.classList.remove("d-none");
  }

  function clearAlert() {
    alertContainer.innerHTML = "";
    alertContainer.classList.add("d-none");
  }

  function buildSearchParams() {
    const selectedProviders = Array.from(
      document.querySelectorAll(".provider-checkbox:checked")
    ).map((cb) => cb.value);

    const params = new URLSearchParams({
      q: keywordInput.value.trim(),
      providers: selectedProviders.join(","),
      price_type: document.getElementById("priceTypeSelect").value,
      max_price: document.getElementById("maxPriceInput").value.trim(),
      level: document.getElementById("levelSelect").value,
      duration: document.getElementById("durationSelect").value,
      certificate: document.getElementById("certificateSelect").value,
      sort: document.getElementById("sortSelect").value,
    });
    return params;
  }

  async function runSearch() {
    const keyword = keywordInput.value.trim();
    clearAlert();

    if (!keyword) {
      showAlert("Please enter a course topic or keyword before searching.", "warning");
      keywordInput.focus();
      return;
    }

    loadingIndicator.classList.remove("d-none");
    resultsGrid.innerHTML = "";
    providerStatusBar.classList.add("d-none");
    cacheBadge.classList.add("d-none");
    searchBtn.disabled = true;

    try {
      const params = buildSearchParams();
      const response = await fetch(`/api/search?${params.toString()}`);
      const data = await response.json();

      if (!response.ok || !data.ok) {
        showAlert(data.error || "Unable to complete search.", "danger");
        resultsSummary.textContent = "Search could not be completed.";
        currentCourses = [];
        return;
      }

      currentCourses = data.courses || [];
      renderProviderStatuses(data.provider_statuses || []);
      renderCourses(currentCourses, keyword, data.unfiltered_total);

      if (data.cached) {
        cacheBadge.classList.remove("d-none");
      }
    } catch (err) {
      showAlert("A network error occurred while searching. Please try again.", "danger");
      resultsSummary.textContent = "Network error.";
    } finally {
      loadingIndicator.classList.add("d-none");
      searchBtn.disabled = false;
    }
  }

  function renderProviderStatuses(statuses) {
    if (!statuses.length) {
      providerStatusBar.classList.add("d-none");
      return;
    }
    providerStatusBar.innerHTML = statuses
      .map((s) => {
        let badgeClass = "text-bg-light border text-dark";
        let icon = "bi-check-circle-fill text-success";
        if (s.status === "timeout" || s.status === "error") {
          badgeClass = "text-bg-warning";
          icon = "bi-exclamation-triangle-fill text-dark";
        } else if (s.status === "unconfigured") {
          badgeClass = "text-bg-secondary";
          icon = "bi-info-circle";
        }
        const modeTag = s.mode === "sample" ? " · Sample" : " · Live";
        const detail = s.status === "ok" ? `${s.count} matches` : (s.message || s.status);
        return `
          <span class="badge ${badgeClass} py-2 px-2 fw-normal">
            <i class="bi ${icon} me-1"></i>
            <strong>${escapeHtml(s.provider_name)}</strong> (${escapeHtml(detail)}${modeTag})
          </span>
        `;
      })
      .join("");
    providerStatusBar.classList.remove("d-none");
  }

  function renderCourses(courses, keyword, unfilteredTotal) {
    if (!courses.length) {
      resultsSummary.textContent = `0 matching courses for "${keyword}".`;
      resultsGrid.innerHTML = `
        <div class="col-12">
          <div class="card border-0 shadow-sm p-4 text-center">
            <i class="bi bi-search fs-1 text-muted mb-2"></i>
            <h3 class="h5 fw-bold">No matching courses found</h3>
            <p class="text-muted mb-0">
              ${unfilteredTotal > 0
                ? `${unfilteredTotal} course(s) were returned by providers, but none matched your active filters. Try relaxing your filters.`
                : "Try a broader keyword (such as Python, SQL, Cloud, or Machine Learning) or enable additional providers."}
            </p>
          </div>
        </div>
      `;
      return;
    }

    resultsSummary.textContent = `Showing ${courses.length} course${courses.length === 1 ? "" : "s"} for "${keyword}"`;

    resultsGrid.innerHTML = courses
      .map((course) => {
        const isChecked = selectedForCompare.has(course.course_id);
        const priceBadge =
          course.is_free === true
            ? `<span class="badge text-bg-success">Free</span>`
            : `<span class="badge text-bg-primary">${escapeHtml(course.price_display)}</span>`;

        const certBadge =
          course.certificate_available === true
            ? `<span class="badge bg-success-subtle text-success-emphasis border"><i class="bi bi-award me-1"></i>Certificate</span>`
            : course.certificate_available === false
            ? `<span class="badge bg-light text-muted border">No certificate</span>`
            : `<span class="badge bg-light text-muted border">Cert: Not specified</span>`;

        const modePill =
          course.source_mode === "sample"
            ? `<span class="badge bg-secondary-subtle text-secondary-emphasis">Sample Data</span>`
            : `<span class="badge bg-info-subtle text-info-emphasis">Live API</span>`;

        return `
          <div class="col-md-6">
            <article class="card h-100 border-0 shadow-sm course-card">
              <div class="card-body d-flex flex-column">
                <div class="d-flex justify-content-between align-items-start gap-2 mb-2">
                  <div class="d-flex flex-wrap gap-1">
                    <span class="badge text-bg-dark">${escapeHtml(course.provider)}</span>
                    ${modePill}
                  </div>
                  ${priceBadge}
                </div>

                <h3 class="h6 fw-bold mb-2">${escapeHtml(course.title)}</h3>
                <p class="card-text small text-muted course-description mb-3">${escapeHtml(course.description)}</p>

                <div class="d-flex flex-wrap gap-2 small text-muted mb-3">
                  <span><i class="bi bi-bar-chart me-1"></i>${escapeHtml(course.level)}</span>
                  <span><i class="bi bi-clock me-1"></i>${escapeHtml(course.duration)}</span>
                </div>

                <div class="mb-3">${certBadge}</div>

                <div class="mt-auto pt-2 border-top d-flex flex-wrap justify-content-between align-items-center gap-2">
                  <div class="form-check mb-0">
                    <input
                      class="form-check-input compare-checkbox"
                      type="checkbox"
                      value="${escapeHtml(course.course_id)}"
                      id="cmp_${escapeHtml(course.course_id)}"
                      ${isChecked ? "checked" : ""}
                    >
                    <label class="form-check-label small" for="cmp_${escapeHtml(course.course_id)}">Compare</label>
                  </div>
                  <div class="d-flex gap-2">
                    <button
                      type="button"
                      class="btn btn-sm btn-outline-secondary view-details-btn"
                      data-course-id="${escapeHtml(course.course_id)}"
                    >
                      Details
                    </button>
                    <a
                      href="${escapeHtml(course.course_url)}"
                      target="_blank"
                      rel="noopener noreferrer"
                      class="btn btn-sm btn-primary"
                    >
                      Visit <i class="bi bi-box-arrow-up-right ms-1"></i>
                    </a>
                  </div>
                </div>
              </div>
            </article>
          </div>
        `;
      })
      .join("");

    attachCardListeners();
  }

  function attachCardListeners() {
    document.querySelectorAll(".view-details-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const cid = btn.dataset.courseId;
        const course = currentCourses.find((c) => c.course_id === cid);
        if (course) openDetailsModal(course);
      });
    });

    document.querySelectorAll(".compare-checkbox").forEach((cb) => {
      cb.addEventListener("change", () => {
        const cid = cb.value;
        if (cb.checked) {
          if (selectedForCompare.size >= 4) {
            cb.checked = false;
            showAlert("You can compare up to 4 courses side by side at a time.", "info");
            return;
          }
          const course = currentCourses.find((c) => c.course_id === cid);
          if (course) selectedForCompare.set(cid, course);
        } else {
          selectedForCompare.delete(cid);
        }
        updateCompareBar();
      });
    });
  }

  function openDetailsModal(course) {
    document.getElementById("detailProviderBadge").textContent = course.provider;
    document.getElementById("detailModalTitle").textContent = course.title;
    document.getElementById("detailExternalLink").href = course.course_url;

    document.getElementById("detailModalBody").innerHTML = `
      <p class="mb-4">${escapeHtml(course.description)}</p>
      <table class="table table-bordered table-sm mb-0">
        <tbody>
          <tr><th style="width: 35%">Provider</th><td>${escapeHtml(course.provider)} (${escapeHtml(course.source_mode)})</td></tr>
          <tr><th>Price / Free Status</th><td>${escapeHtml(course.price_display)}</td></tr>
          <tr><th>Course Level</th><td>${escapeHtml(course.level)}</td></tr>
          <tr><th>Duration</th><td>${escapeHtml(course.duration)}</td></tr>
          <tr><th>Certificate</th><td>${escapeHtml(course.certificate_display)}</td></tr>
          <tr><th>Last Checked (UTC)</th><td>${escapeHtml(course.last_checked)}</td></tr>
        </tbody>
      </table>
    `;
    detailModal.show();
  }

  function updateCompareBar() {
    const count = selectedForCompare.size;
    if (count === 0) {
      compareBar.classList.add("d-none");
      return;
    }
    compareBar.classList.remove("d-none");
    compareCountText.textContent = `${count} course${count === 1 ? "" : "s"} selected for comparison (choose 2–4)`;
    openCompareBtn.disabled = count < 2;
  }

  openCompareBtn.addEventListener("click", () => {
    const courses = Array.from(selectedForCompare.values());
    if (courses.length < 2) return;

    const headerCols = courses
      .map((c) => `<th>${escapeHtml(c.title)}<div class="small fw-normal text-muted">${escapeHtml(c.provider)}</div></th>`)
      .join("");

    const rows = [
      ["Provider", (c) => escapeHtml(c.provider)],
      ["Data Source", (c) => escapeHtml(c.source_mode === "sample" ? "Sample Dataset" : "Live API")],
      ["Price / Free", (c) => escapeHtml(c.price_display)],
      ["Level", (c) => escapeHtml(c.level)],
      ["Duration", (c) => escapeHtml(c.duration)],
      ["Certificate", (c) => escapeHtml(c.certificate_display)],
      ["Last Checked", (c) => escapeHtml(c.last_checked)],
      [
        "Official Link",
        (c) =>
          `<a href="${escapeHtml(c.course_url)}" target="_blank" rel="noopener noreferrer" class="btn btn-sm btn-primary">Open Page <i class="bi bi-box-arrow-up-right ms-1"></i></a>`,
      ],
    ];

    const bodyHtml = rows
      .map(
        ([label, getter]) =>
          `<tr><th class="table-light">${label}</th>${courses.map((c) => `<td>${getter(c)}</td>`).join("")}</tr>`
      )
      .join("");

    document.getElementById("compareModalBody").innerHTML = `
      <div class="table-responsive">
        <table class="table table-bordered align-middle mb-0">
          <thead class="table-light">
            <tr><th style="width: 16%">Attribute</th>${headerCols}</tr>
          </thead>
          <tbody>${bodyHtml}</tbody>
        </table>
      </div>
    `;
    compareModal.show();
  });

  clearCompareBtn.addEventListener("click", () => {
    selectedForCompare.clear();
    document.querySelectorAll(".compare-checkbox").forEach((cb) => {
      cb.checked = false;
    });
    updateCompareBar();
  });

  searchForm.addEventListener("submit", (e) => {
    e.preventDefault();
    runSearch();
  });

  document.querySelectorAll(".topic-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      keywordInput.value = chip.dataset.topic;
      runSearch();
    });
  });

  document.querySelectorAll(".filter-control, .provider-checkbox").forEach((el) => {
    el.addEventListener("change", () => {
      if (keywordInput.value.trim()) {
        runSearch();
      }
    });
  });

  document.getElementById("resetFiltersBtn").addEventListener("click", () => {
    document.querySelectorAll(".provider-checkbox:not(:disabled)").forEach((cb) => {
      cb.checked = true;
    });
    document.getElementById("priceTypeSelect").value = "all";
    document.getElementById("maxPriceInput").value = "";
    document.getElementById("levelSelect").value = "all";
    document.getElementById("durationSelect").value = "all";
    document.getElementById("certificateSelect").value = "all";
    document.getElementById("sortSelect").value = "relevance";
    if (keywordInput.value.trim()) {
      runSearch();
    }
  });
});
