(() => {
    "use strict";

    const alertBox = document.getElementById("admin-alert");
    const usersLimit = 20;
    const tokensLimit = 25;
    let csrfToken = null;
    let usersOffset = 0;
    let tokensOffset = 0;
    let services = [];
    let counters = [];
    let queueRefreshTimer = null;
    let qrScanStream = null;
    let qrScanFrame = null;
    const charts = {};

    class ApiError extends Error {
        constructor(message, status) {
            super(message);
            this.status = status;
        }
    }

    function showAlert(message, type = "danger") {
        alertBox.className = `alert alert-${type} admin-alert`;
        alertBox.textContent = message;
        alertBox.classList.remove("d-none");
        alertBox.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }

    function hideAlert() {
        alertBox.classList.add("d-none");
        alertBox.textContent = "";
    }

    async function refreshCsrf() {
        const response = await fetch("/api/auth/csrf", {
            credentials: "same-origin",
            headers: { Accept: "application/json" },
        });
        const data = await response.json();
        if (!response.ok || !data.csrf_token) {
            throw new ApiError(data.message || "Could not start a secure session.", response.status);
        }
        csrfToken = data.csrf_token;
    }

    async function api(url, options = {}) {
        const method = (options.method || "GET").toUpperCase();
        const headers = new Headers(options.headers || {});
        headers.set("Accept", "application/json");
        if (options.body !== undefined) headers.set("Content-Type", "application/json");
        if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
            if (!csrfToken) await refreshCsrf();
            headers.set("X-CSRFToken", csrfToken);
        }

        let response;
        try {
            response = await fetch(url, {
                ...options,
                method,
                headers,
                credentials: "same-origin",
                body: options.body === undefined ? undefined : JSON.stringify(options.body),
            });
        } catch {
            throw new ApiError("Unable to reach the server. Check your connection and try again.", 0);
        }

        let data;
        try {
            data = await response.json();
        } catch {
            throw new ApiError("The server returned an unexpected response.", response.status);
        }
        if (data.csrf_token) csrfToken = data.csrf_token;
        if (!response.ok) {
            const error = new ApiError(data.message || "The request could not be completed.", response.status);
            if (response.status === 401) {
                window.location.replace("/admin/login");
            }
            throw error;
        }
        return data;
    }

    function handleError(error) {
        if (error.status !== 401) showAlert(error.message || "Something went wrong. Please try again.");
    }

    function makeElement(tag, className, text) {
        const element = document.createElement(tag);
        if (className) element.className = className;
        if (text !== undefined && text !== null) element.textContent = String(text);
        return element;
    }

    function formatDate(value, includeTime = false) {
        if (!value) return "—";
        const source = /^\d{4}-\d{2}-\d{2}$/.test(value) ? `${value}T12:00:00` : value;
        const parsed = new Date(source);
        if (Number.isNaN(parsed.getTime())) return String(value);
        return new Intl.DateTimeFormat(
            undefined,
            includeTime ? { dateStyle: "medium", timeStyle: "short" } : { dateStyle: "medium" },
        ).format(parsed);
    }

    function localDateString(date = new Date()) {
        const year = date.getFullYear();
        const month = String(date.getMonth() + 1).padStart(2, "0");
        const day = String(date.getDate()).padStart(2, "0");
        return `${year}-${month}-${day}`;
    }

    function statusBadge(status) {
        const accepted = new Set(["waiting", "serving", "completed", "skipped", "cancelled"]);
        const value = accepted.has(status) ? status : "unknown";
        return makeElement("span", `admin-status status-${value}`, value);
    }

    function activeBadge(active) {
        return makeElement(
            "span",
            `admin-status ${active ? "admin-status-active" : "admin-status-inactive"}`,
            active ? "Active" : "Inactive",
        );
    }

    function tableCell(value, className = "") {
        return makeElement("td", className, value || "—");
    }

    function emptyRow(tableBody, columnCount, message) {
        const row = document.createElement("tr");
        const cell = makeElement("td", "table-loading", message);
        cell.colSpan = columnCount;
        row.append(cell);
        tableBody.replaceChildren(row);
    }

    function setBusy(button, busy, label) {
        if (!button) return;
        button.disabled = busy;
        const labelElement = button.querySelector(".button-label");
        if (labelElement && label) labelElement.textContent = busy ? "Working…" : label;
        button.querySelector(".spinner-border")?.classList.toggle("d-none", !busy);
    }

    function drawChart(key, canvasId, config) {
        const canvas = document.getElementById(canvasId);
        if (!canvas || !window.Chart) return;
        charts[key]?.destroy();
        charts[key] = new window.Chart(canvas, config);
    }

    function chartOptions() {
        return {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { labels: { usePointStyle: true, boxWidth: 8, padding: 18 } },
            },
        };
    }

    function drawOverviewCharts(summary) {
        const serviceRows = summary.services || [];
        drawChart("overviewServices", "overview-service-chart", {
            type: "bar",
            data: {
                labels: serviceRows.map((service) => service.name),
                datasets: [
                    { label: "Waiting", data: serviceRows.map((service) => service.waiting), backgroundColor: "#e9b64d", borderRadius: 5 },
                    { label: "Serving", data: serviceRows.map((service) => service.serving), backgroundColor: "#2563d9", borderRadius: 5 },
                    { label: "Completed", data: serviceRows.map((service) => service.completed), backgroundColor: "#53ae84", borderRadius: 5 },
                ],
            },
            options: {
                ...chartOptions(),
                scales: {
                    x: { stacked: true, grid: { display: false } },
                    y: { stacked: true, beginAtZero: true, ticks: { precision: 0 }, grid: { color: "#edf0f5" } },
                },
            },
        });
        drawChart("overviewStatus", "overview-status-chart", {
            type: "doughnut",
            data: {
                labels: ["Waiting", "Serving", "Completed", "Cancelled", "Skipped"],
                datasets: [{
                    data: [
                        summary.waiting_tokens,
                        summary.serving_tokens,
                        summary.completed_tokens,
                        summary.cancelled_tokens,
                        summary.skipped_tokens,
                    ],
                    backgroundColor: ["#e9b64d", "#2563d9", "#53ae84", "#d56b78", "#8b9bb1"],
                    borderWidth: 0,
                    hoverOffset: 5,
                }],
            },
            options: { ...chartOptions(), cutout: "68%" },
        });
    }

    async function loadSummary() {
        const summary = await api("/api/admin/summary");
        document.getElementById("metric-users").textContent = summary.total_users;
        document.getElementById("metric-tokens").textContent = summary.total_tokens_today;
        document.getElementById("metric-waiting").textContent = summary.waiting_tokens;
        document.getElementById("metric-serving").textContent = summary.serving_tokens;
        document.getElementById("metric-completed").textContent = summary.completed_tokens;
        document.getElementById("metric-cancelled").textContent = summary.cancelled_tokens;
        document.getElementById("today-label").textContent = new Intl.DateTimeFormat(undefined, {
            dateStyle: "full",
        }).format(new Date());
        drawOverviewCharts(summary);
        return summary;
    }

    async function loadAppointments() {
        const params = new URLSearchParams();
        const search = document.getElementById("appointment-search")?.value.trim();
        const date = document.getElementById("appointment-filter-date")?.value;
        const serviceId = document.getElementById("appointment-filter-service")?.value;
        const status = document.getElementById("appointment-filter-status")?.value;
        if (search) params.set("search", search);
        if (date) params.set("date", date);
        if (serviceId) params.set("service_id", serviceId);
        if (status) params.set("status", status);

        const data = await api(`/api/appointments/admin?${params}`);
        const body = document.getElementById("appointment-admin-body");
        body.replaceChildren();
        if (!data.appointments.length) {
            emptyRow(body, 6, "No appointments found.");
            return;
        }
        data.appointments.forEach((appointment) => {
            const row = document.createElement("tr");
            row.append(
                tableCell(appointment.booking_reference),
                tableCell(appointment.full_name),
                tableCell(appointment.service_name),
                tableCell(`${appointment.appointment_date} ${String(appointment.start_time).slice(0, 5)}- ${String(appointment.end_time).slice(0, 5)}`),
            );
            const statusCell = document.createElement("td");
            statusCell.append(makeElement("span", "admin-status", appointment.status));
            row.append(statusCell);
            const actions = document.createElement("td");
            actions.className = "text-end";
            const group = makeElement("div", "action-group");
            if (["booked", "confirmed", "checked_in"].includes(appointment.status)) {
                const confirm = makeActionButton("Confirm", "btn-outline-brand", async () => {
                    await updateAppointmentStatus(appointment.appointment_id, "confirmed");
                });
                const complete = makeActionButton("Complete", "btn-success", async () => {
                    await updateAppointmentStatus(appointment.appointment_id, "completed");
                });
                const cancel = makeActionButton("Cancel", "btn-outline-danger", async () => {
                    await updateAppointmentStatus(appointment.appointment_id, "cancelled");
                });
                group.append(confirm, complete, cancel);
            }
            actions.append(group);
            row.append(actions);
            body.append(row);
        });
    }

    async function updateAppointmentStatus(appointmentId, status) {
        await api(`/api/appointments/admin/${appointmentId}/status`, {
            method: "PATCH",
            body: { status },
        });
        await loadAppointments();
    }

    async function loadAdvancedQueue() {
        const stats = await api("/api/queue/stats");
        const statusElement = document.getElementById("advanced-queue-status");
        statusElement.textContent =
            stats.queue_status.charAt(0).toUpperCase() + stats.queue_status.slice(1);

        const container = document.getElementById("advanced-queue-stats");
        container.replaceChildren();
        [
            ["Waiting", stats.totals.waiting],
            ["Serving", stats.totals.serving],
            ["Completed", stats.totals.completed],
            ["Cancelled", stats.totals.cancelled],
            ["Skipped", stats.totals.skipped],
        ].forEach(([label, value]) => {
            const column = makeElement("div", "col-6 col-lg");
            const card = makeElement("article", "admin-metric");
            card.append(makeElement("span", "admin-metric-label", label));
            card.append(makeElement("strong", "", String(value)));
            column.append(card);
            container.append(column);
        });

        const recent = await api("/api/queue/recent-calls");
        const body = document.getElementById("recent-calls-body");
        body.replaceChildren();
        if (!recent.calls.length) {
            emptyRow(body, 5, "No recent calls.");
        } else {
            recent.calls.forEach((call) => {
                const row = document.createElement("tr");
                row.append(
                    tableCell(`#${call.token_number}`),
                    tableCell(call.service_name),
                    tableCell(call.counter_name || "—"),
                    tableCell(call.appointment_id ? "Appointment" : "Walk-in"),
                    tableCell(formatDate(call.changed_at, true)),
                );
                body.append(row);
            });
        }
    }

    async function changeQueueOperation(action) {
        const result = await api(`/api/queue/operations/${action}`, {
            method: "POST",
            body: {},
        });
        showAlert(`Queue ${result.queue_status}.`, "success");
        await Promise.all([loadAdvancedQueue(), loadQueue()]);
    }

    async function loadNotifications() {
        const data = await api("/api/admin/notifications");
        const summary = data.summary || {};
        const summaryContainer = document.getElementById("notification-summary");
        summaryContainer.replaceChildren();
        [
            ["Total", summary.total ?? 0],
            ["Successful", summary.sent ?? 0],
            ["Failed", summary.failed ?? 0],
            ["Email", summary.email_count ?? 0],
            ["SMS", summary.sms_count ?? 0],
        ].forEach(([label, value]) => {
            const column = makeElement("div", "col-6 col-lg");
            const card = makeElement("article", "admin-metric");
            card.append(makeElement("span", "admin-metric-label", label));
            card.append(makeElement("strong", "", String(value)));
            column.append(card);
            summaryContainer.append(column);
        });

        const body = document.getElementById("notification-table-body");
        body.replaceChildren();
        if (!data.activity.length) {
            emptyRow(body, 6, "No notification activity.");
            return;
        }
        data.activity.forEach((item) => {
            const row = document.createElement("tr");
            row.append(
                tableCell(item.notification_type),
                tableCell(item.delivery_channel),
                tableCell(item.status),
                tableCell(item.recipient),
                tableCell(item.retry_count),
                tableCell(formatDate(item.created_at, true)),
            );
            body.append(row);
        });
    }

    async function loadPredictionOverview() {
        const data = await api("/api/admin/predictions");
        const body = document.getElementById("prediction-overview-body");
        body.replaceChildren();
        if (!data.predictions.length) {
            const row = document.createElement("tr");
            const cell = makeElement("td", "table-loading", "No active services.");
            cell.colSpan = 4;
            row.append(cell);
            body.append(row);
            return;
        }
        data.predictions.forEach((prediction) => {
            const row = document.createElement("tr");
            row.append(
                tableCell(prediction.service_name),
                tableCell(prediction.waiting_count),
                tableCell(prediction.active_counters),
                tableCell(
                    prediction.average_predicted_wait_minutes === null
                        ? "Not available"
                        : `${prediction.average_predicted_wait_minutes} min`,
                ),
                tableCell(
                    prediction.average_actual_wait_minutes === null
                        ? "Not available"
                        : `${prediction.average_actual_wait_minutes} min`,
                ),
            );
            body.append(row);
        });
    }

    function renderUserRow(user) {
        const row = document.createElement("tr");
        const person = document.createElement("td");
        person.append(
            makeElement("strong", "table-primary-text", user.full_name),
            makeElement("small", "table-subtext", `ID ${user.user_id}`),
        );
        row.append(
            person,
            tableCell(user.email),
            tableCell(user.phone),
            tableCell(user.admin_role || "User"),
        );
        const status = document.createElement("td");
        status.append(activeBadge(user.is_active));
        row.append(status, tableCell(formatDate(user.created_at)), tableCell(formatDate(user.last_login_at, true)));
        return row;
    }

    async function loadUsers() {
        const body = document.getElementById("users-table-body");
        const params = new URLSearchParams({
            limit: String(usersLimit),
            offset: String(usersOffset),
        });
        const search = document.getElementById("user-search").value.trim();
        const active = document.getElementById("user-active-filter").value;
        if (search) params.set("search", search);
        if (active) params.set("active", active);

        const data = await api(`/api/admin/users?${params}`);
        body.replaceChildren();
        if (!data.users.length) {
            emptyRow(body, 7, "No user accounts match these filters.");
        } else {
            data.users.forEach((user) => body.append(renderUserRow(user)));
        }
        const first = data.total ? usersOffset + 1 : 0;
        const last = Math.min(usersOffset + data.users.length, data.total);
        document.getElementById("users-page-info").textContent =
            `${first}–${last} of ${data.total} accounts`;
        document.getElementById("users-prev").disabled = usersOffset === 0;
        document.getElementById("users-next").disabled = usersOffset + usersLimit >= data.total;
    }

    function fillServiceSelect(select, availableOnly, includePlaceholder = true) {
        const previous = select.value;
        select.replaceChildren();
        if (includePlaceholder) {
            const placeholder = makeElement("option", "", "Choose a service");
            placeholder.value = "";
            select.append(placeholder);
        }
        services
            .filter((service) => !availableOnly || service.is_active)
            .forEach((service) => {
                const option = makeElement(
                    "option",
                    "",
                    `${service.service_code} · ${service.name}${service.is_active ? "" : " (inactive)"}`,
                );
                option.value = service.service_id;
                option.disabled = availableOnly && !service.is_active;
                select.append(option);
            });
        if (previous && [...select.options].some((option) => option.value === previous)) {
            select.value = previous;
        }
    }

    async function loadServices() {
        const data = await api("/api/services/admin");
        services = data.services;
        const body = document.getElementById("services-table-body");
        body.replaceChildren();
        if (!services.length) {
            emptyRow(body, 5, "No services have been configured.");
        } else {
            services.forEach((service) => {
                const row = document.createElement("tr");
                row.append(
                    makeElement("td", "fw-semibold", service.service_code),
                    tableCell(service.name),
                    tableCell(service.description || "—"),
                );
                const status = document.createElement("td");
                status.append(activeBadge(service.is_active));
                const actions = document.createElement("td");
                actions.className = "text-end";
                const group = makeElement("div", "action-group");
                const edit = makeElement("button", "btn btn-sm btn-outline-secondary", "Edit");
                edit.type = "button";
                edit.addEventListener("click", () => openServiceModal(service));
                const remove = makeElement("button", "btn btn-sm btn-outline-danger", "Delete");
                remove.type = "button";
                remove.disabled = !service.is_active;
                remove.addEventListener("click", () => archiveService(service));
                group.append(edit, remove);
                actions.append(group);
                row.append(status, actions);
                body.append(row);
            });
        }
        fillServiceSelect(document.getElementById("counter-service"), true);
        fillServiceSelect(document.getElementById("queue-service"), true);
        fillServiceSelect(document.getElementById("token-service-filter"), false);
        fillServiceSelect(document.getElementById("slot-service"), true);
        fillServiceSelect(document.getElementById("appointment-filter-service"), true, false);
        updateQueueCounters();
        return services;
    }

    function openServiceModal(service = null) {
        const form = document.getElementById("service-form");
        form.reset();
        document.getElementById("service-id").value = service?.service_id || "";
        document.getElementById("service-code").value = service?.service_code || "";
        document.getElementById("service-name").value = service?.name || "";
        document.getElementById("service-description").value = service?.description || "";
        document.getElementById("service-active").checked = service ? Boolean(service.is_active) : true;
        document.getElementById("service-modal-title").textContent = service ? "Edit service" : "Add service";
        bootstrap.Modal.getOrCreateInstance(document.getElementById("service-modal")).show();
    }

    async function archiveService(service) {
        if (!window.confirm(`Archive “${service.name}” and deactivate its counters? Existing token history will be kept.`)) {
            return;
        }
        try {
            await api(`/api/services/${service.service_id}`, { method: "DELETE" });
            showAlert("Service archived. Existing token history has been retained.", "success");
            await Promise.all([loadServices(), loadCounters(), loadSummary()]);
        } catch (error) {
            handleError(error);
        }
    }

    async function saveService(event) {
        event.preventDefault();
        const form = event.currentTarget;
        if (!form.reportValidity()) return;
        const id = document.getElementById("service-id").value;
        const payload = {
            service_code: document.getElementById("service-code").value.trim(),
            name: document.getElementById("service-name").value.trim(),
            description: document.getElementById("service-description").value.trim() || null,
        };
        if (id) payload.is_active = document.getElementById("service-active").checked;
        try {
            await api(id ? `/api/services/${id}` : "/api/services", {
                method: id ? "PATCH" : "POST",
                body: payload,
            });
            bootstrap.Modal.getInstance(document.getElementById("service-modal"))?.hide();
            showAlert(id ? "Service updated." : "Service created.", "success");
            await Promise.all([loadServices(), loadCounters(), loadSummary()]);
        } catch (error) {
            handleError(error);
        }
    }

    function renderCounterRow(counter) {
        const row = document.createElement("tr");
        row.append(
            tableCell(counter.name, "fw-semibold"),
            tableCell(counter.counter_code),
            tableCell(counter.service_name),
        );
        const status = document.createElement("td");
        status.append(activeBadge(counter.is_active));
        const actions = document.createElement("td");
        actions.className = "text-end";
        const group = makeElement("div", "action-group");
        const edit = makeElement("button", "btn btn-sm btn-outline-secondary", "Edit");
        edit.type = "button";
        edit.addEventListener("click", () => openCounterModal(counter));
        const toggle = makeElement(
            "button",
            `btn btn-sm ${counter.is_active ? "btn-outline-danger" : "btn-outline-success"}`,
            counter.is_active ? "Disable" : "Enable",
        );
        toggle.type = "button";
        toggle.addEventListener("click", () => setCounterActive(counter, !counter.is_active));
        group.append(edit, toggle);
        actions.append(group);
        row.append(status, actions);
        return row;
    }

    async function loadCounters() {
        const data = await api("/api/counters/admin");
        counters = data.counters;
        const body = document.getElementById("counters-table-body");
        body.replaceChildren();
        if (!counters.length) {
            emptyRow(body, 5, "No counters have been configured.");
        } else {
            counters.forEach((counter) => body.append(renderCounterRow(counter)));
        }
        updateQueueCounters();
    }

    function openCounterModal(counter = null) {
        const form = document.getElementById("counter-form");
        form.reset();
        document.getElementById("counter-id").value = counter?.counter_id || "";
        document.getElementById("counter-code").value = counter?.counter_code || "";
        document.getElementById("counter-name").value = counter?.name || "";
        document.getElementById("counter-modal-title").textContent = counter ? "Edit counter" : "Add counter";
        const serviceSelect = document.getElementById("counter-service");
        if (counter && ![...serviceSelect.options].some((option) => option.value === String(counter.service_id))) {
            const service = services.find((item) => item.service_id === counter.service_id);
            if (service) {
                const option = makeElement("option", "", `${service.service_code} · ${service.name} (inactive)`);
                option.value = service.service_id;
                option.disabled = true;
                serviceSelect.append(option);
            }
        }
        serviceSelect.disabled = Boolean(counter);
        if (counter) serviceSelect.value = counter.service_id;
        document.getElementById("counter-active-wrap").classList.toggle("d-none", !counter);
        document.getElementById("counter-active").checked = Boolean(counter?.is_active);
        bootstrap.Modal.getOrCreateInstance(document.getElementById("counter-modal")).show();
    }

    async function saveCounter(event) {
        event.preventDefault();
        const form = event.currentTarget;
        if (!form.reportValidity()) return;
        const id = document.getElementById("counter-id").value;
        const payload = {
            counter_code: document.getElementById("counter-code").value.trim(),
            name: document.getElementById("counter-name").value.trim(),
        };
        if (id) {
            payload.is_active = document.getElementById("counter-active").checked;
        } else {
            payload.service_id = Number(document.getElementById("counter-service").value);
        }
        try {
            await api(id ? `/api/counters/${id}` : "/api/counters", {
                method: id ? "PATCH" : "POST",
                body: payload,
            });
            bootstrap.Modal.getInstance(document.getElementById("counter-modal"))?.hide();
            showAlert(id ? "Counter updated." : "Counter created.", "success");
            await Promise.all([loadCounters(), loadQueue()]);
        } catch (error) {
            handleError(error);
        }
    }

    async function setCounterActive(counter, isActive) {
        try {
            await api(`/api/counters/${counter.counter_id}`, {
                method: "PATCH",
                body: { is_active: isActive },
            });
            showAlert(`Counter ${isActive ? "enabled" : "disabled"}.`, "success");
            await Promise.all([loadCounters(), loadQueue()]);
        } catch (error) {
            handleError(error);
        }
    }

    function updateQueueCounters() {
        const serviceSelect = document.getElementById("queue-service");
        const counterSelect = document.getElementById("queue-counter");
        if (!serviceSelect || !counterSelect) return;
        const previous = counterSelect.value;
        counterSelect.replaceChildren(makeElement("option", "", "Choose counter"));
        const eligible = counters.filter(
            (counter) => counter.is_active && counter.service_id === Number(serviceSelect.value),
        );
        eligible.forEach((counter) => {
            const option = makeElement("option", "", `${counter.counter_code} · ${counter.name}`);
            option.value = counter.counter_id;
            counterSelect.append(option);
        });
        if (eligible.some((counter) => String(counter.counter_id) === previous)) {
            counterSelect.value = previous;
        }
        counterSelect.disabled = eligible.length === 0;
    }

    async function callNext(event) {
        event.preventDefault();
        const form = event.currentTarget;
        if (!form.reportValidity()) return;
        const button = document.getElementById("call-next-button");
        setBusy(button, true, "Call next token");
        try {
            const result = await api("/api/queue/next", {
                method: "POST",
                body: {
                    service_id: Number(document.getElementById("queue-service").value),
                    counter_id: Number(document.getElementById("queue-counter").value),
                },
            });
            showAlert(`Token #${result.token.token_number} is now serving.`, "success");
            await refreshDashboardData();
        } catch (error) {
            handleError(error);
        } finally {
            setBusy(button, false, "Call next token");
        }
    }

    function renderOverviewQueue(tokens) {
        const body = document.getElementById("overview-queue-body");
        const activeTokens = tokens
            .filter((token) => token.status === "serving" || token.status === "waiting")
            .slice(0, 5);
        body.replaceChildren();
        if (!activeTokens.length) {
            emptyRow(body, 4, "No active tokens in today's queue.");
            return;
        }
        activeTokens.forEach((token) => {
            const row = document.createElement("tr");
            row.append(
                makeElement("td", "fw-semibold", `#${token.token_number}`),
                tableCell(token.service_name),
                tableCell(token.counter_name || "Waiting for a counter"),
            );
            const status = document.createElement("td");
            status.append(statusBadge(token.status));
            row.append(status);
            body.append(row);
        });
    }

    function stopQrScanner() {
        if (qrScanFrame !== null) {
            window.cancelAnimationFrame(qrScanFrame);
            qrScanFrame = null;
        }
        qrScanStream?.getTracks().forEach((track) => track.stop());
        qrScanStream = null;
        const video = document.getElementById("qr-scan-video");
        video.srcObject = null;
        video.classList.add("d-none");
        document.getElementById("start-qr-scan").textContent = "Start camera scanner";
    }

    async function scanQrFrame(detector) {
        if (!qrScanStream) return;
        try {
            const codes = await detector.detect(document.getElementById("qr-scan-video"));
            if (!qrScanStream) return;
            if (codes.length) {
                document.getElementById("verification-reference").value = codes[0].rawValue;
                stopQrScanner();
                document.getElementById("verify-token-form").requestSubmit();
                return;
            }
        } catch {
            stopQrScanner();
            showAlert("The QR scanner stopped unexpectedly. You can enter the reference manually.", "warning");
            return;
        }
        qrScanFrame = window.requestAnimationFrame(() => scanQrFrame(detector));
    }

    async function toggleQrScanner() {
        if (qrScanStream) {
            stopQrScanner();
            return;
        }
        if (!window.BarcodeDetector || !navigator.mediaDevices?.getUserMedia) {
            showAlert("Camera QR scanning is not supported in this browser. Use a scanner to enter the QR reference.", "warning");
            return;
        }
        try {
            const detector = new window.BarcodeDetector({ formats: ["qr_code"] });
            qrScanStream = await navigator.mediaDevices.getUserMedia({
                video: { facingMode: { ideal: "environment" } },
                audio: false,
            });
            const video = document.getElementById("qr-scan-video");
            video.srcObject = qrScanStream;
            video.classList.remove("d-none");
            document.getElementById("start-qr-scan").textContent = "Stop camera scanner";
            await video.play();
            scanQrFrame(detector);
        } catch {
            stopQrScanner();
            showAlert("Could not start the camera. Check browser permissions and use HTTPS or localhost.", "warning");
        }
    }

    async function verifyToken(event) {
        event.preventDefault();
        const input = document.getElementById("verification-reference");
        const reference = input.value.trim();
        const button = document.getElementById("verify-token-button");
        const result = document.getElementById("token-verification-result");
        if (!reference) return;

        button.disabled = true;
        result.className = "mt-3";
        result.textContent = "";
        try {
            const data = await api("/api/queue/verify", {
                method: "POST",
                body: { verification_reference: reference },
            });
            result.className = "alert alert-success mt-3 mb-0";
            result.textContent = `Token #${data.token.token_number} verified · ${data.token.service_name} · ${data.token.status}`;
            input.value = "";
        } catch (error) {
            result.className = "alert alert-danger mt-3 mb-0";
            result.textContent = error.message || "Token verification failed.";
            handleError(error);
        } finally {
            button.disabled = false;
        }
    }

    function makeActionButton(label, className, action) {
        const button = makeElement("button", `btn btn-sm ${className}`, label);
        button.type = "button";
        button.addEventListener("click", action);
        return button;
    }

    async function changeTokenStatus(tokenId, status) {
        try {
            await api(`/api/queue/tokens/${tokenId}/status`, {
                method: "PATCH",
                body: { status },
            });
            showAlert(`Token status changed to ${status}.`, "success");
            await refreshDashboardData();
        } catch (error) {
            handleError(error);
        }
    }

    function openPriorityModal(token) {
        document.getElementById("priority-token-id").value = token.token_id;
        document.getElementById("priority-value").value = token.priority_type;
        bootstrap.Modal.getOrCreateInstance(document.getElementById("priority-modal")).show();
    }

    async function savePriority(event) {
        event.preventDefault();
        const tokenId = document.getElementById("priority-token-id").value;
        const priorityType = document.getElementById("priority-value").value;
        try {
            await api(`/api/queue/tokens/${tokenId}/priority`, {
                method: "PATCH",
                body: { priority_type: priorityType },
            });
            bootstrap.Modal.getInstance(document.getElementById("priority-modal"))?.hide();
            showAlert("Token priority updated.", "success");
            await Promise.all([loadQueue(), loadTokens()]);
        } catch (error) {
            handleError(error);
        }
    }

    function renderQueueRow(token) {
        const row = document.createElement("tr");
        const tokenCell = document.createElement("td");
        tokenCell.append(
            makeElement("strong", "table-primary-text", `#${token.token_number}`),
            makeElement("small", "table-subtext", formatDate(token.token_date)),
        );
        const userCell = document.createElement("td");
        userCell.append(
            makeElement("span", "table-primary-text", token.user_name || "Walk-in"),
            makeElement("small", "table-subtext", token.user_name ? token.user_email || "" : "No registered account"),
        );
        row.append(tokenCell, userCell, tableCell(token.service_name));
        row.append(tableCell(token.counter_name || "—"));
        const priorityCell = document.createElement("td");
        priorityCell.append(
            makeElement("span", `priority-badge priority-${token.priority_type}`, token.priority_type),
        );
        row.append(priorityCell);
        const statusCell = document.createElement("td");
        statusCell.append(statusBadge(token.status));
        row.append(statusCell);

        const actionsCell = document.createElement("td");
        actionsCell.className = "text-end";
        const actions = makeElement("div", "action-group");
        if (token.status === "waiting") {
            actions.append(makeActionButton("Priority", "btn-outline-brand", () => openPriorityModal(token)));
            actions.append(makeActionButton("Skip", "btn-outline-secondary", () => changeTokenStatus(token.token_id, "skipped")));
            actions.append(makeActionButton("Cancel", "btn-outline-danger", () => changeTokenStatus(token.token_id, "cancelled")));
        } else if (token.status === "serving") {
            actions.append(makeActionButton("Complete", "btn-success", () => changeTokenStatus(token.token_id, "completed")));
            actions.append(makeActionButton("Skip", "btn-outline-secondary", () => changeTokenStatus(token.token_id, "skipped")));
            actions.append(makeActionButton("Cancel", "btn-outline-danger", () => changeTokenStatus(token.token_id, "cancelled")));
        } else if (token.status === "skipped") {
            actions.append(makeActionButton("Requeue", "btn-outline-brand", () => changeTokenStatus(token.token_id, "waiting")));
        }
        actionsCell.append(actions);
        row.append(actionsCell);
        return row;
    }

    async function loadQueue() {
        const body = document.getElementById("queue-table-body");
        const [waiting, serving, skipped] = await Promise.all([
            api("/api/queue?status=waiting&limit=100"),
            api("/api/queue?status=serving&limit=100"),
            api("/api/queue?status=skipped&limit=100"),
        ]);
        const tokens = [...serving.tokens, ...waiting.tokens, ...skipped.tokens];
        renderOverviewQueue(tokens);
        body.replaceChildren();
        if (!tokens.length) {
            emptyRow(body, 7, "There are no waiting, serving, or skipped tokens today.");
        } else {
            tokens.forEach((token) => body.append(renderQueueRow(token)));
        }
    }

    function makeTokenRow(token) {
        const row = document.createElement("tr");
        row.append(
            makeElement("td", "fw-semibold", `#${token.token_number}`),
            tableCell(formatDate(token.token_date)),
            tableCell(token.user_name || "Walk-in"),
            tableCell(token.service_name),
            tableCell(token.counter_name || "—"),
        );
        const priorityCell = document.createElement("td");
        priorityCell.append(makeElement("span", `priority-badge priority-${token.priority_type}`, token.priority_type));
        row.append(priorityCell);
        const statusCell = document.createElement("td");
        statusCell.append(statusBadge(token.status));
        row.append(statusCell);
        return row;
    }

    async function loadTokens() {
        const body = document.getElementById("all-tokens-body");
        const params = new URLSearchParams({
            limit: String(tokensLimit),
            offset: String(tokensOffset),
        });
        const fromDate = document.getElementById("token-from-date").value;
        const toDate = document.getElementById("token-to-date").value;
        const status = document.getElementById("token-status-filter").value;
        const service = document.getElementById("token-service-filter").value;
        if (fromDate) params.set("from_date", fromDate);
        if (toDate) params.set("to_date", toDate);
        if (status) params.set("status", status);
        if (service) params.set("service_id", service);

        const data = await api(`/api/admin/tokens?${params}`);
        body.replaceChildren();
        if (!data.tokens.length) {
            emptyRow(body, 7, "No tokens match these filters.");
        } else {
            data.tokens.forEach((token) => body.append(makeTokenRow(token)));
        }
        const first = data.total ? tokensOffset + 1 : 0;
        const last = Math.min(tokensOffset + data.tokens.length, data.total);
        document.getElementById("tokens-page-info").textContent =
            `${first}–${last} of ${data.total} tokens`;
        document.getElementById("tokens-prev").disabled = tokensOffset === 0;
        document.getElementById("tokens-next").disabled = tokensOffset + tokensLimit >= data.total;
    }

    function drawReportCharts(report) {
        const rows = report.services || [];
        drawChart("reportServices", "report-service-chart", {
            type: "bar",
            data: {
                labels: rows.map((service) => service.name),
                datasets: [{
                    label: "Tokens",
                    data: rows.map((service) => service.total),
                    backgroundColor: "#2563d9",
                    borderRadius: 6,
                    maxBarThickness: 38,
                }],
            },
            options: {
                ...chartOptions(),
                indexAxis: "y",
                scales: {
                    x: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: "#edf0f5" } },
                    y: { grid: { display: false } },
                },
                plugins: { legend: { display: false } },
            },
        });
        const totals = report.totals;
        drawChart("reportStatus", "report-status-chart", {
            type: "doughnut",
            data: {
                labels: ["Waiting", "Serving", "Completed", "Cancelled", "Skipped"],
                datasets: [{
                    data: [totals.waiting, totals.serving, totals.completed, totals.cancelled, totals.skipped],
                    backgroundColor: ["#e9b64d", "#2563d9", "#53ae84", "#d56b78", "#8b9bb1"],
                    borderWidth: 0,
                    hoverOffset: 5,
                }],
            },
            options: { ...chartOptions(), cutout: "68%" },
        });
    }

    function renderReportSummary(report) {
        const container = document.getElementById("report-summary");
        container.replaceChildren();
        const values = [
            ["Total tokens", report.totals.total],
            ["Completed", report.totals.completed],
            ["Waiting", report.totals.waiting],
            ["Cancelled", report.totals.cancelled],
        ];
        values.forEach(([label, value]) => {
            const column = makeElement("div", "col-6 col-xl-3");
            const item = makeElement("div", "report-stat");
            item.append(makeElement("span", "", label), makeElement("strong", "", value));
            column.append(item);
            container.append(column);
        });
    }

    async function loadReport() {
        const period = document.getElementById("report-period").value;
        const today = new Date();
        const toDate = localDateString(today);
        const fromDate = period === "monthly"
            ? localDateString(new Date(today.getFullYear(), today.getMonth(), 1))
            : toDate;
        const params = new URLSearchParams({ from_date: fromDate, to_date: toDate });
        const report = await api(`/api/reports?${params}`);
        renderReportSummary(report);
        drawReportCharts(report);
    }

    async function refreshDashboardData() {
        hideAlert();
        try {
            await Promise.all([
                loadSummary(),
                loadQueue(),
                loadTokens(),
            ]);
        } catch (error) {
            handleError(error);
        }
    }

    function setupNavigation() {
        const sidebar = document.getElementById("admin-sidebar");
        const backdrop = document.getElementById("admin-backdrop");
        const toggle = document.getElementById("sidebar-toggle");
        const closeSidebar = () => {
            sidebar.classList.remove("is-open");
            backdrop.classList.remove("is-visible");
            toggle.setAttribute("aria-expanded", "false");
        };
        toggle.addEventListener("click", () => {
            const isOpen = sidebar.classList.toggle("is-open");
            backdrop.classList.toggle("is-visible", isOpen);
            toggle.setAttribute("aria-expanded", String(isOpen));
        });
        backdrop.addEventListener("click", closeSidebar);
        document.querySelectorAll(".admin-nav-link").forEach((link) => {
            link.addEventListener("click", () => {
                document.querySelectorAll(".admin-nav-link").forEach((item) => item.classList.remove("active"));
                link.classList.add("active");
                closeSidebar();
            });
        });
        document.querySelectorAll("[data-jump]").forEach((link) => {
            link.addEventListener("click", () => {
                const target = document.querySelector(`#${link.dataset.jump}`);
                document.querySelectorAll(".admin-nav-link").forEach((item) => {
                    item.classList.toggle("active", item.dataset.section === link.dataset.jump);
                });
                target?.scrollIntoView({ behavior: "smooth" });
            });
        });
        document.getElementById("admin-logout").addEventListener("click", async () => {
            try {
                await api("/api/admin/logout", { method: "POST" });
                window.location.assign("/admin/login");
            } catch (error) {
                handleError(error);
            }
        });
    }

    function setupForms() {
        ["start", "pause", "resume", "stop"].forEach((action) => {
            document.getElementById(`queue-${action}-button`).addEventListener("click", async () => {
                try {
                    await changeQueueOperation(action);
                } catch (error) {
                    handleError(error);
                }
            });
        });
        document.getElementById("voice-settings-form").addEventListener("submit", async (event) => {
            event.preventDefault();
            try {
                await api("/api/queue/voice/settings", {
                    method: "PATCH",
                    body: {
                        enabled: document.getElementById("voice-enabled").checked,
                        language: document.getElementById("voice-language").value,
                        rate: Number(document.getElementById("voice-rate").value),
                        volume: Number(document.getElementById("voice-volume").value),
                        include_customer_name: document.getElementById("voice-customer-name").checked,
                    },
                });
                showAlert("Voice announcement settings saved.", "success");
            } catch (error) {
                handleError(error);
            }
        });
        document.getElementById("test-voice-button").addEventListener("click", () => {
            if (!("speechSynthesis" in window) || !("SpeechSynthesisUtterance" in window)) {
                showAlert("This browser does not support voice announcements.", "danger");
                return;
            }
            const language = document.getElementById("voice-language").value;
            const text = language === "hi-IN"
                ? "टोकन संख्या ए वन जीरो टू, कृपया काउंटर संख्या दो पर जाएँ।"
                : "Token number A102, please proceed to counter number 2.";
            const utterance = new SpeechSynthesisUtterance(text);
            utterance.lang = language;
            utterance.rate = Number(document.getElementById("voice-rate").value);
            utterance.volume = Number(document.getElementById("voice-volume").value);
            window.speechSynthesis.cancel();
            window.speechSynthesis.speak(utterance);
        });
        document.getElementById("appointments-filter-form").addEventListener("submit", async (event) => {
            event.preventDefault();
            try { await loadAppointments(); } catch (error) { handleError(error); }
        });
        document.getElementById("appointment-slot-form").addEventListener("submit", async (event) => {
            event.preventDefault();
            try {
                await api("/api/appointments/admin/slots", {
                    method: "POST",
                    body: {
                        service_id: Number(document.getElementById("slot-service").value),
                        appointment_date: document.getElementById("slot-date").value,
                        start_time: document.getElementById("slot-start").value,
                        end_time: document.getElementById("slot-end").value,
                        capacity: Number(document.getElementById("slot-capacity").value),
                    },
                });
                showAlert("Appointment time slot created.", "success");
            } catch (error) {
                handleError(error);
            }
        });
        document.getElementById("users-filter-form").addEventListener("submit", async (event) => {
            event.preventDefault();
            usersOffset = 0;
            try {
                await loadUsers();
            } catch (error) {
                handleError(error);
            }
        });
        document.getElementById("users-prev").addEventListener("click", async () => {
            usersOffset = Math.max(0, usersOffset - usersLimit);
            try { await loadUsers(); } catch (error) { handleError(error); }
        });
        document.getElementById("users-next").addEventListener("click", async () => {
            usersOffset += usersLimit;
            try { await loadUsers(); } catch (error) { handleError(error); }
        });
        document.getElementById("service-form").addEventListener("submit", saveService);
        document.getElementById("counter-form").addEventListener("submit", saveCounter);
        document.getElementById("priority-form").addEventListener("submit", savePriority);
        document.getElementById("call-next-form").addEventListener("submit", callNext);
        document.getElementById("verify-token-form").addEventListener("submit", verifyToken);
        document.getElementById("start-qr-scan").addEventListener("click", toggleQrScanner);
        document.getElementById("queue-service").addEventListener("change", updateQueueCounters);
        document.getElementById("refresh-queue-button").addEventListener("click", async () => {
            try { await loadQueue(); } catch (error) { handleError(error); }
        });
        document.getElementById("tokens-filter-form").addEventListener("submit", async (event) => {
            event.preventDefault();
            tokensOffset = 0;
            try { await loadTokens(); } catch (error) { handleError(error); }
        });
        document.getElementById("tokens-prev").addEventListener("click", async () => {
            tokensOffset = Math.max(0, tokensOffset - tokensLimit);
            try { await loadTokens(); } catch (error) { handleError(error); }
        });
        document.getElementById("tokens-next").addEventListener("click", async () => {
            tokensOffset += tokensLimit;
            try { await loadTokens(); } catch (error) { handleError(error); }
        });
        document.getElementById("report-period").addEventListener("change", async () => {
            try { await loadReport(); } catch (error) { handleError(error); }
        });
        document.getElementById("add-service-button").addEventListener("click", () => openServiceModal());
        document.getElementById("add-counter-button").addEventListener("click", () => openCounterModal());
    }

    async function startDashboard() {
        setupNavigation();
        setupForms();
        document.getElementById("today-label").textContent = new Intl.DateTimeFormat(undefined, {
            dateStyle: "full",
        }).format(new Date());
        try {
            await refreshCsrf();
            try {
                const voice = await api("/api/queue/voice/settings");
                document.getElementById("voice-enabled").checked = voice.settings.enabled;
                document.getElementById("voice-language").value = voice.settings.language;
                document.getElementById("voice-rate").value = voice.settings.rate;
                document.getElementById("voice-volume").value = voice.settings.volume;
                document.getElementById("voice-customer-name").checked =
                    voice.settings.include_customer_name;
            } catch (error) {
                handleError(error);
            }
            await Promise.all([loadServices(), loadCounters()]);
            await Promise.all([
                loadSummary(),
                loadUsers(),
                loadQueue(),
                loadTokens(),
                loadReport(),
                loadPredictionOverview(),
                loadNotifications(),
                loadAppointments(),
                loadAdvancedQueue(),
            ]);
        } catch (error) {
            handleError(error);
        }
        queueRefreshTimer = window.setInterval(async () => {
            try {
                await Promise.all([
                    loadSummary(),
                    loadQueue(),
                    loadPredictionOverview(),
                    loadNotifications(),
                    loadAdvancedQueue(),
                ]);
            } catch (error) {
                handleError(error);
            }
        }, 10000);
        window.addEventListener("beforeunload", () => {
            if (queueRefreshTimer) window.clearInterval(queueRefreshTimer);
            stopQrScanner();
        });
    }

    document.addEventListener("DOMContentLoaded", startDashboard);
})();
