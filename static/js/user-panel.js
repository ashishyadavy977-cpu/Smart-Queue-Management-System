(() => {
    "use strict";

    const alertBox = document.getElementById("global-alert");
    const page = document.body.dataset.page;
    let csrfToken = null;
    let liveRefreshTimer = null;
    let selectedTokenId = null;

    class ApiError extends Error {
        constructor(message, status) {
            super(message);
            this.status = status;
        }
    }

    function showAlert(message, type = "danger") {
        if (!alertBox) return;
        alertBox.className = `alert alert-${type} app-alert`;
        alertBox.textContent = message;
        alertBox.classList.remove("d-none");
        alertBox.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }

    function hideAlert() {
        if (!alertBox) return;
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
        if (options.body !== undefined) {
            headers.set("Content-Type", "application/json");
        }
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
            throw new ApiError(data.message || "The request could not be completed.", response.status);
        }
        return data;
    }

    function showRequestError(error) {
        if (error.status === 401 && !["login", "register", "admin-login"].includes(page)) {
            window.location.replace("/login");
            return;
        }
        showAlert(error.message || "Something went wrong. Please try again.");
    }

    function setBusy(form, busy) {
        const button = form.querySelector('button[type="submit"]');
        if (!button) return;
        button.disabled = busy;
        button.querySelector(".button-label")?.classList.toggle("opacity-50", busy);
        button.querySelector(".spinner-border")?.classList.toggle("d-none", !busy);
    }

    function statusBadge(status) {
        const allowed = new Set(["waiting", "serving", "completed", "skipped", "cancelled"]);
        const value = allowed.has(status) ? status : "unknown";
        const badge = document.createElement("span");
        badge.className = `status-badge status-${value}`;
        badge.textContent = value;
        return badge;
    }

    function formatDate(value, includeTime = false) {
        if (!value) return "—";
        const source = /^\d{4}-\d{2}-\d{2}$/.test(value) ? `${value}T12:00:00` : value;
        const parsed = new Date(source);
        if (Number.isNaN(parsed.getTime())) return String(value);
        const options = includeTime
            ? { dateStyle: "medium", timeStyle: "short" }
            : { dateStyle: "medium" };
        return new Intl.DateTimeFormat(undefined, options).format(parsed);
    }

    function emptyState(message) {
        const element = document.createElement("div");
        element.className = "empty-state";
        element.textContent = message;
        return element;
    }

    function cell(text) {
        const element = document.createElement("td");
        element.textContent = text || "—";
        return element;
    }

    async function initAuthForm() {
        const isRegister = page === "register";
        const isAdminLogin = page === "admin-login";
        const form = document.getElementById(isRegister ? "register-form" : "login-form");
        if (!form) return;
        form.addEventListener("submit", async (event) => {
            event.preventDefault();
            hideAlert();
            if (!form.reportValidity()) return;

            const values = new FormData(form);
            const password = values.get("password");
            if (isRegister && password !== values.get("confirm_password")) {
                showAlert("The passwords do not match.");
                return;
            }

            const body = {
                email: values.get("email"),
                password,
            };
            if (isRegister) {
                body.full_name = values.get("full_name");
                if (values.get("phone")) body.phone = values.get("phone");
            }

            setBusy(form, true);
            try {
                await api(
                    isRegister
                        ? "/api/auth/register"
                        : isAdminLogin
                            ? "/api/admin/login"
                            : "/api/auth/login",
                    {
                    method: "POST",
                    body,
                    },
                );
                window.location.assign(isAdminLogin ? "/admin" : "/dashboard");
            } catch (error) {
                showRequestError(error);
            } finally {
                setBusy(form, false);
            }
        });
    }

    async function initLogout() {
        const button = document.getElementById("logout-button");
        if (!button) return;
        button.addEventListener("click", async () => {
            button.disabled = true;
            try {
                await api("/api/auth/logout", { method: "POST" });
                window.location.assign("/login");
            } catch (error) {
                button.disabled = false;
                showRequestError(error);
            }
        });
    }

    function makeTokenRow(token) {
        const row = document.createElement("div");
        row.className = "token-row";
        const main = document.createElement("div");
        main.className = "token-row-main";
        const number = document.createElement("div");
        number.className = "token-number";
        number.textContent = `Token ${token.token_number}`;
        const meta = document.createElement("div");
        meta.className = "token-meta";
        meta.textContent = `${token.service_name} · ${formatDate(token.token_date)}`;
        main.append(number, meta);
        row.append(main, statusBadge(token.status));
        if (token.status === "waiting" || token.status === "serving") {
            const link = document.createElement("a");
            link.className = "btn btn-sm btn-outline-brand";
            link.href = `/live-queue?token_id=${encodeURIComponent(token.token_id)}`;
            link.textContent = "Track";
            row.append(link);
        }
        return row;
    }

    function makeServiceMiniRow(service) {
        const row = document.createElement("div");
        row.className = "service-mini-row";
        const main = document.createElement("div");
        main.className = "service-mini-main";
        const name = document.createElement("div");
        name.className = "fw-semibold";
        name.textContent = service.name;
        const code = document.createElement("div");
        code.className = "token-meta";
        code.textContent = service.service_code;
        main.append(name, code);
        const link = document.createElement("a");
        link.className = "text-link";
        link.href = `/book-token?service_id=${encodeURIComponent(service.service_id)}`;
        link.textContent = "Select";
        row.append(main, link);
        return row;
    }

    async function initAppointments() {
        const serviceSelect = document.getElementById("appointment-service");
        const dateInput = document.getElementById("appointment-date");
        const slotSelect = document.getElementById("appointment-slot");
        const form = document.getElementById("appointment-booking-form");
        const confirmation = document.getElementById("appointment-confirmation");
        const today = new Date();
        dateInput.min = [
            today.getFullYear(),
            String(today.getMonth() + 1).padStart(2, "0"),
            String(today.getDate()).padStart(2, "0"),
        ].join("-");

        const serviceData = await api("/api/services");
        serviceData.services.forEach((service) => {
            const option = document.createElement("option");
            option.value = service.service_id;
            option.textContent = `${service.service_code} · ${service.name}`;
            serviceSelect.append(option);
        });

        async function loadSlots() {
            slotSelect.replaceChildren();
            slotSelect.disabled = true;
            if (!serviceSelect.value || !dateInput.value) return;
            const data = await api(
                `/api/appointments/slots?${new URLSearchParams({
                    service_id: serviceSelect.value,
                    date: dateInput.value,
                })}`,
            );
            if (!data.slots.length) {
                slotSelect.append(new Option("No available slots", ""));
                return;
            }
            slotSelect.append(new Option("Choose a time slot", ""));
            data.slots.forEach((slot) => {
                slotSelect.append(
                    new Option(
                        `${String(slot.start_time).slice(0, 5)} - ${String(slot.end_time).slice(0, 5)} (${slot.capacity - slot.booked_count} available)`,
                        slot.slot_id,
                    ),
                );
            });
            slotSelect.disabled = false;
        }

        async function loadAppointments() {
            const all = await api("/api/appointments");
            const upcoming = await api("/api/appointments?upcoming=true");
            const upcomingContainer = document.getElementById("appointment-upcoming");
            const historyContainer = document.getElementById("appointment-history");
            upcomingContainer.replaceChildren();
            historyContainer.replaceChildren();

            if (!upcoming.appointments.length) {
                upcomingContainer.append(emptyState("No upcoming appointments."));
            } else {
                upcoming.appointments.forEach((appointment) => {
                    const row = document.createElement("article");
                    row.className = "created-token mb-2";
                    row.append(
                        cellText("strong", `${appointment.service_name} · ${appointment.status}`),
                        cellText("small", `${appointment.appointment_date} · ${String(appointment.start_time).slice(0, 5)} · ${appointment.booking_reference}`),
                    );
                    const actions = document.createElement("div");
                    actions.className = "d-flex gap-2 mt-2";
                    const cancel = document.createElement("button");
                    cancel.type = "button";
                    cancel.className = "btn btn-outline-danger btn-sm";
                    cancel.textContent = "Cancel";
                    cancel.addEventListener("click", async () => {
                        try {
                            await api(`/api/appointments/${appointment.appointment_id}/cancel`, {
                                method: "PATCH",
                                body: {},
                            });
                            showAlert("Appointment cancelled.", "success");
                            await loadAppointments();
                        } catch (error) {
                            showRequestError(error);
                        }
                    });
                    actions.append(cancel);
                    row.append(actions);
                    upcomingContainer.append(row);
                });
            }

            if (!all.appointments.length) {
                historyContainer.append(emptyState("No appointment history."));
            } else {
                all.appointments.forEach((appointment) => {
                    const row = document.createElement("div");
                    row.className = "created-token mb-2";
                    row.append(
                        cellText("strong", `${appointment.service_name} · ${appointment.status}`),
                        cellText("small", `${appointment.appointment_date} · ${String(appointment.start_time).slice(0, 5)} · ${appointment.booking_reference}`),
                    );
                    historyContainer.append(row);
                });
            }
        }

        serviceSelect.addEventListener("change", loadSlots);
        dateInput.addEventListener("change", loadSlots);
        form.addEventListener("submit", async (event) => {
            event.preventDefault();
            if (!form.reportValidity()) return;
            try {
                const result = await api("/api/appointments", {
                    method: "POST",
                    body: {
                        service_id: Number(serviceSelect.value),
                        slot_id: Number(slotSelect.value),
                    },
                });
                confirmation.classList.remove("d-none");
                confirmation.textContent =
                    `Appointment confirmed. Reference: ${result.appointment.booking_reference}`;
                showAlert("Appointment booked successfully.", "success");
                await loadSlots();
                await loadAppointments();
            } catch (error) {
                showRequestError(error);
            }
        });

        await loadAppointments();
    }

    function cellText(tag, text) {
        const elementNode = document.createElement(tag);
        elementNode.textContent = text;
        return elementNode;
    }

    async function initDashboard() {
        try {
            try {
                const personal = await api("/api/reports/customer");
                document.getElementById("personal-total-tokens").textContent =
                    personal.tokens.total_tokens;
                document.getElementById("personal-total-appointments").textContent =
                    personal.appointments.total_appointments;
                document.getElementById("personal-completed-tokens").textContent =
                    personal.tokens.completed_tokens;
                document.getElementById("personal-cancelled-appointments").textContent =
                    personal.appointments.cancelled_appointments;
            } catch (error) {
                showRequestError(error);
            }
            const preferenceForm = document.getElementById("notification-preferences-form");
            if (preferenceForm) {
                try {
                    const preferenceData = await api("/api/notifications/preferences");
                    document.getElementById("email-notifications").checked =
                        preferenceData.preferences.email_enabled;
                    document.getElementById("sms-notifications").checked =
                        preferenceData.preferences.sms_enabled;
                    document.getElementById("token-status-notifications").checked =
                        preferenceData.preferences.token_status_enabled;
                    document.getElementById("appointment-reminders").checked =
                        preferenceData.preferences.appointment_reminder_enabled;
                    document.getElementById("queue-updates").checked =
                        preferenceData.preferences.queue_updates_enabled;
                    document.getElementById("notification-preference-status").textContent =
                        "Preferences loaded";
                    preferenceForm.addEventListener("submit", async (event) => {
                        event.preventDefault();
                        try {
                            await api("/api/notifications/preferences", {
                                method: "PATCH",
                                body: {
                                    email_enabled: document.getElementById("email-notifications").checked,
                                    sms_enabled: document.getElementById("sms-notifications").checked,
                                    token_status_enabled: document.getElementById("token-status-notifications").checked,
                                    appointment_reminder_enabled: document.getElementById("appointment-reminders").checked,
                                    queue_updates_enabled: document.getElementById("queue-updates").checked,
                                },
                            });
                            document.getElementById("notification-preference-status").textContent =
                                "Preferences saved";
                            showAlert("Notification preferences saved.", "success");
                        } catch (error) {
                            showRequestError(error);
                        }
                    });
                } catch (error) {
                    document.getElementById("notification-preference-status").textContent =
                        "Unavailable";
                    showRequestError(error);
                }
            }
            const [summary, tokens, serviceData] = await Promise.all([
                api("/api/dashboard"),
                api("/api/tokens?limit=5"),
                api("/api/services"),
            ]);
            document.getElementById("dashboard-name").textContent =
                summary.user?.full_name || "there";
            const counts = summary.scope === "admin" ? summary.totals : summary.counts;
            document.getElementById("metric-waiting").textContent = counts.waiting ?? "—";
            document.getElementById("metric-serving").textContent = counts.serving ?? "—";
            document.getElementById("metric-completed").textContent = counts.completed ?? "—";

            const tokenList = document.getElementById("dashboard-tokens");
            tokenList.replaceChildren();
            if (!tokens.tokens.length) {
                tokenList.append(emptyState("You haven’t booked a token yet."));
            } else {
                tokens.tokens.slice(0, 5).forEach((token) => tokenList.append(makeTokenRow(token)));
            }

            const activeToken = tokens.tokens.find((token) =>
                token.status === "waiting" || token.status === "serving"
            );
            const predictionTime = document.getElementById("dashboard-prediction-time");
            const predictionDetails = document.getElementById("dashboard-prediction-details");
            const predictionLink = document.getElementById("dashboard-prediction-link");
            if (activeToken) {
                try {
                    const prediction = await api(`/api/queue/prediction/${encodeURIComponent(activeToken.token_id)}`);
                    if (prediction.estimated_wait_minutes === null) {
                        predictionTime.textContent = "Not available yet";
                    } else if (prediction.estimated_wait_minutes === 0) {
                        predictionTime.textContent = "Now";
                    } else {
                        predictionTime.textContent = `About ${prediction.estimated_wait_minutes} min`;
                    }
                    predictionDetails.textContent =
                        `${prediction.customers_ahead} ahead · ${prediction.confidence_level} confidence`;
                    predictionLink.href = `/live-queue?token_id=${encodeURIComponent(activeToken.token_id)}`;
                    predictionLink.classList.remove("d-none");
                } catch (error) {
                    predictionTime.textContent = "Prediction unavailable";
                    predictionDetails.textContent = error.message || "The queue estimate could not be loaded.";
                }
            } else {
                predictionTime.textContent = "No active token";
                predictionDetails.textContent = "Book a token to see your waiting estimate.";
                predictionLink.classList.add("d-none");
            }

            const serviceList = document.getElementById("dashboard-services");
            serviceList.replaceChildren();
            if (!serviceData.services.length) {
                serviceList.append(emptyState("No services are available right now."));
            } else {
                serviceData.services.slice(0, 4).forEach((service) => {
                    serviceList.append(makeServiceMiniRow(service));
                });
            }
        } catch (error) {
            showRequestError(error);
        }
    }

    function makeServiceCard(service) {
        const column = document.createElement("div");
        column.className = "col-12 col-md-6 col-xl-4";
        const card = document.createElement("article");
        card.className = "content-card service-card";
        const heading = document.createElement("div");
        heading.className = "d-flex align-items-center gap-3 mb-3";
        const icon = document.createElement("span");
        icon.className = "service-icon";
        icon.setAttribute("aria-hidden", "true");
        icon.textContent = service.service_code.slice(0, 1);
        const text = document.createElement("div");
        const name = document.createElement("h2");
        name.className = "card-title";
        name.textContent = service.name;
        const code = document.createElement("span");
        code.className = "token-meta";
        code.textContent = service.service_code;
        text.append(name, code);
        heading.append(icon, text);
        const description = document.createElement("p");
        description.className = "service-description mb-0";
        description.textContent = service.description || "Join the queue for this service.";
        const link = document.createElement("a");
        link.className = "btn btn-outline-brand w-100";
        link.href = `/book-token?service_id=${encodeURIComponent(service.service_id)}`;
        link.textContent = "Choose this service";
        card.append(heading, description, link);
        column.append(card);
        return column;
    }

    async function initServices() {
        const container = document.getElementById("service-list");
        try {
            const data = await api("/api/services");
            container.replaceChildren();
            if (!data.services.length) {
                const column = document.createElement("div");
                column.className = "col-12";
                column.append(emptyState("No active services are available right now."));
                container.append(column);
                return;
            }
            data.services.forEach((service) => container.append(makeServiceCard(service)));
        } catch (error) {
            container.replaceChildren();
            showRequestError(error);
        }
    }

    function setButtonBusy(button, busy) {
        if (!button) return;
        button.disabled = busy;
        button.querySelector(".button-label")?.classList.toggle("opacity-50", busy);
        button.querySelector(".spinner-border")?.classList.toggle("d-none", !busy);
    }

    async function initBooking() {
        const form = document.getElementById("book-token-form");
        const select = document.getElementById("service-select");
        const button = document.getElementById("book-token-button");
        const description = document.getElementById("selected-service-description");
        const result = document.getElementById("created-token");
        let services = [];
        try {
            const data = await api("/api/services");
            services = data.services;
            select.replaceChildren();
            const placeholder = document.createElement("option");
            placeholder.value = "";
            placeholder.textContent = services.length ? "Select a service…" : "No active services available";
            select.append(placeholder);
            services.forEach((service) => {
                const option = document.createElement("option");
                option.value = service.service_id;
                option.textContent = `${service.name} (${service.service_code})`;
                select.append(option);
            });
            const requestedService = new URLSearchParams(window.location.search).get("service_id");
            if (requestedService && services.some((item) => String(item.service_id) === requestedService)) {
                select.value = requestedService;
            }
            button.disabled = services.length === 0;
        } catch (error) {
            showRequestError(error);
            return;
        }

        const updateDescription = () => {
            const service = services.find((item) => String(item.service_id) === select.value);
            description.textContent = service?.description || "";
        };
        select.addEventListener("change", updateDescription);
        updateDescription();

        form.addEventListener("submit", async (event) => {
            event.preventDefault();
            hideAlert();
            if (!select.value) {
                select.focus();
                showAlert("Choose an available service first.", "warning");
                return;
            }
            setButtonBusy(button, true);
            result.classList.add("d-none");
            try {
                const data = await api("/api/tokens", {
                    method: "POST",
                    body: { service_id: Number(select.value) },
                });
                const service = services.find((item) => item.service_id === data.token.service_id);
                const title = document.createElement("strong");
                title.className = "d-block text-success";
                title.textContent = `Token ${data.token.token_number} is booked`;
                const detail = document.createElement("span");
                detail.className = "d-block small mt-1";
                detail.textContent = `${service?.name || "Selected service"} · ${formatDate(data.token.token_date)} · Counter assigned when called`;
                const link = document.createElement("a");
                link.className = "btn btn-sm btn-success mt-3";
                link.href = `/live-queue?token_id=${encodeURIComponent(data.token.token_id)}`;
                link.textContent = "View live queue";
                result.replaceChildren(title, detail, link);
                result.classList.remove("d-none");
            } catch (error) {
                showRequestError(error);
            } finally {
                setButtonBusy(button, false);
            }
        });
    }

    function makeHistoryRow(token) {
        const row = document.createElement("tr");
        const number = cell(`#${token.token_number}`);
        number.className = "fw-semibold";
        row.append(
            number,
            cell(token.service_name),
            cell(formatDate(token.token_date)),
            cell(token.counter_name || (token.counter_id ? `Counter ${token.counter_id}` : "Not assigned")),
        );
        const statusCell = document.createElement("td");
        statusCell.append(statusBadge(token.status));
        row.append(statusCell);
        const actionCell = document.createElement("td");
        if (token.status === "waiting" || token.status === "serving") {
            const link = document.createElement("a");
            link.className = "text-link";
            link.href = `/live-queue?token_id=${encodeURIComponent(token.token_id)}`;
            link.textContent = "Track";
            actionCell.append(link);
        } else {
            actionCell.textContent = "—";
        }
        row.append(actionCell);
        return row;
    }

    function makeEventRow(event) {
        const row = document.createElement("div");
        row.className = "event-row";
        const marker = document.createElement("span");
        marker.className = "event-marker";
        marker.setAttribute("aria-hidden", "true");
        const copy = document.createElement("div");
        copy.className = "event-copy";
        const number = document.createElement("strong");
        number.textContent = `Token #${event.token_number}`;
        const message = document.createElement("span");
        message.textContent = ` · ${event.event_type.replaceAll("_", " ")} — ${event.status}`;
        copy.append(number, message);
        if (event.note) {
            const note = document.createElement("div");
            note.className = "token-meta";
            note.textContent = event.note;
            copy.append(note);
        }
        const time = document.createElement("time");
        time.className = "event-date";
        time.dateTime = event.changed_at;
        time.textContent = formatDate(event.changed_at, true);
        row.append(marker, copy, time);
        return row;
    }

    async function initHistory() {
        const tableBody = document.getElementById("token-history-body");
        const eventList = document.getElementById("token-events");
        try {
            const [tokens, history] = await Promise.all([
                api("/api/tokens?limit=100"),
                api("/api/tokens/history?limit=100"),
            ]);
            tableBody.replaceChildren();
            if (!tokens.tokens.length) {
                const row = document.createElement("tr");
                const column = cell("No tokens booked yet.");
                column.colSpan = 6;
                column.className = "empty-state";
                row.append(column);
                tableBody.append(row);
            } else {
                tokens.tokens.forEach((token) => tableBody.append(makeHistoryRow(token)));
            }

            eventList.replaceChildren();
            if (!history.history.length) {
                eventList.append(emptyState("Queue events will appear here after you book a token."));
            } else {
                history.history.forEach((item) => eventList.append(makeEventRow(item)));
            }
        } catch (error) {
            showRequestError(error);
        }
    }

    function renderCurrentServing(entries) {
        const container = document.getElementById("currently-serving");
        container.replaceChildren();
        if (!entries.length) {
            container.append(emptyState("No token is being served for this service yet."));
            return;
        }
        entries.forEach((entry) => {
            const row = document.createElement("div");
            row.className = "serving-row";
            const token = document.createElement("strong");
            token.className = "serving-number";
            token.textContent = `#${entry.token_number}`;
            const counter = document.createElement("span");
            counter.className = "serving-counter";
            counter.textContent = entry.counter_name || `Counter ${entry.counter_id}`;
            row.append(token, counter);
            container.append(row);
        });
    }

    function renderQueueSummary(nextWaiting, waitingTotal) {
        const container = document.getElementById("queue-summary");
        container.replaceChildren();
        [
            ["Next waiting", nextWaiting ? `#${nextWaiting.token_number}` : "None"],
            ["Total waiting", waitingTotal],
        ].forEach(([label, value]) => {
            const item = document.createElement("div");
            item.className = "live-detail";
            const name = document.createElement("span");
            name.textContent = label;
            const content = document.createElement("strong");
            content.textContent = String(value);
            item.append(name, content);
            container.append(item);
        });
    }

    async function refreshLiveStatus() {
        if (!selectedTokenId) return;
        if (liveRefreshTimer) {
            window.clearTimeout(liveRefreshTimer);
            liveRefreshTimer = null;
        }
        const tokenId = selectedTokenId;
        try {
            const data = await api(`/api/tokens/${encodeURIComponent(tokenId)}/status`);
            if (selectedTokenId !== tokenId) return;
            const token = data.token;
            const details = document.getElementById("live-token-details");
            details.replaceChildren();

            const number = document.createElement("div");
            number.className = "live-token-number";
            number.textContent = `#${token.token_number}`;
            const service = document.createElement("div");
            service.className = "live-token-service";
            service.textContent = token.service_name;
            const badgeWrap = document.createElement("div");
            badgeWrap.className = "mt-3";
            badgeWrap.append(statusBadge(token.status));
            if (data.queue_status === "paused") {
                const message = document.createElement("span");
                message.className = "d-block mt-2 text-secondary small";
                message.textContent = "Queue paused";
                badgeWrap.append(message);
            } else if (token.status === "waiting") {
                const message = document.createElement("span");
                message.className = "d-block mt-2 text-secondary small";
                message.textContent = "Waiting for call";
                badgeWrap.append(message);
            } else if (token.status === "serving") {
                const message = document.createElement("span");
                message.className = "d-block mt-2 text-secondary small";
                message.textContent = "Currently serving";
                badgeWrap.append(message);
            }
            const grid = document.createElement("div");
            grid.className = "live-detail-grid";
            const values = [
                ["Date", formatDate(token.token_date)],
                ["Counter", token.counter_name || "Not assigned"],
                ["Booking type", data.live_tracking?.booking_type || (token.appointment_id ? "Appointment" : "Walk-in")],
                ["Queue position", data.live_tracking?.queue_position ?? "—"],
                ["Queue status", data.queue_status === "paused"
                    ? "Queue paused"
                    : data.queue_status === "stopped"
                        ? "Queue stopped"
                        : "Operating normally"],
                ["Waiting total", data.live_tracking?.waiting_total ?? "—"],
                ["Total served today", data.live_tracking?.total_served_today ?? "—"],
                ["People ahead", data.people_ahead === null ? "—" : data.people_ahead],
                [
                    "Estimated wait",
                    data.prediction?.estimated_wait_minutes === null
                        ? "Not available yet"
                        : data.prediction?.estimated_wait_minutes === 0
                            ? "Now"
                            : `About ${data.prediction?.estimated_wait_minutes ?? data.estimated_wait_minutes} min`,
                ],
                ["Expected call", data.prediction?.estimated_call_time
                    ? new Intl.DateTimeFormat(undefined, { dateStyle: "short", timeStyle: "short" })
                        .format(new Date(data.prediction.estimated_call_time))
                    : "Not available"],
                ["Prediction confidence", data.prediction?.confidence_level || "Unavailable"],
                ["Last updated", data.prediction?.last_updated
                    ? formatDate(data.prediction.last_updated, true)
                    : "Not available"],
            ];
            values.forEach(([label, value]) => {
                const item = document.createElement("div");
                item.className = "live-detail";
                const name = document.createElement("span");
                name.textContent = label;
                const content = document.createElement("strong");
                content.textContent = String(value);
                item.append(name, content);
                grid.append(item);
            });
            const qrPanel = document.createElement("div");
            qrPanel.className = "token-qr-panel mt-4";
            const qrLabel = document.createElement("span");
            qrLabel.className = "d-block mb-2 fw-semibold";
            qrLabel.textContent = "Token verification QR";
            const qrImage = document.createElement("img");
            qrImage.className = "token-qr-image";
            qrImage.alt = `Verification QR code for token ${token.token_number}`;
            qrImage.src = `/api/tokens/${encodeURIComponent(token.token_id)}/qr`;
            qrPanel.append(qrLabel, qrImage);
            details.append(number, service, badgeWrap, grid, qrPanel);

            const cancelButton = document.getElementById("cancel-token-button");
            cancelButton.classList.toggle("d-none", token.status !== "waiting");
            renderCurrentServing(data.current_serving);
            renderQueueSummary(data.next_waiting, data.waiting_total);

            if (token.status === "waiting" || token.status === "serving") {
                liveRefreshTimer = window.setTimeout(refreshLiveStatus, 10000);
            }
        } catch (error) {
            if (selectedTokenId !== tokenId) return;
            if (error.status === 401) {
                window.location.replace("/login");
                return;
            }
            showRequestError(error);
        }
    }

    async function initLiveQueue() {
        const select = document.getElementById("live-token-select");
        const requestedId = new URLSearchParams(window.location.search).get("token_id");
        try {
            const data = await api("/api/tokens?limit=100");
            select.replaceChildren();
            if (!data.tokens.length) {
                const option = document.createElement("option");
                option.value = "";
                option.textContent = "No tokens yet";
                select.append(option);
                document.getElementById("live-token-details").replaceChildren(
                    emptyState("Book a token to follow its live status."),
                );
                renderCurrentServing([]);
                return;
            }
            data.tokens.forEach((token) => {
                const option = document.createElement("option");
                option.value = token.token_id;
                option.textContent = `#${token.token_number} · ${token.service_name} · ${token.status}`;
                select.append(option);
            });

            const chosen = data.tokens.find((token) => String(token.token_id) === requestedId)
                || data.tokens.find((token) => token.status === "waiting" || token.status === "serving")
                || data.tokens[0];
            select.value = chosen.token_id;
            selectedTokenId = chosen.token_id;
            await refreshLiveStatus();
        } catch (error) {
            showRequestError(error);
        }

        select.addEventListener("change", async () => {
            selectedTokenId = select.value || null;
            if (liveRefreshTimer) {
                window.clearTimeout(liveRefreshTimer);
                liveRefreshTimer = null;
            }
            if (selectedTokenId) await refreshLiveStatus();
        });

        document.getElementById("cancel-token-button").addEventListener("click", async (event) => {
            const button = event.currentTarget;
            button.disabled = true;
            try {
                await api(`/api/tokens/${encodeURIComponent(selectedTokenId)}/cancel`, {
                    method: "PATCH",
                    body: {},
                });
                showAlert("Your waiting token was cancelled.", "success");
                await refreshLiveStatus();
            } catch (error) {
                showRequestError(error);
            } finally {
                button.disabled = false;
            }
        });
    }

    document.addEventListener("DOMContentLoaded", async () => {
        document.querySelectorAll(".user-nav-link[data-page-link]").forEach((link) => {
            link.classList.toggle("active", link.dataset.pageLink === page);
        });
        const sidebar = document.getElementById("user-sidebar");
        const backdrop = document.getElementById("user-sidebar-backdrop");
        const sidebarToggle = document.getElementById("user-sidebar-toggle");
        const closeSidebar = () => {
            sidebar?.classList.remove("is-open");
            backdrop?.classList.remove("is-visible");
            sidebarToggle?.setAttribute("aria-expanded", "false");
        };
        sidebarToggle?.addEventListener("click", () => {
            const isOpen = sidebar.classList.toggle("is-open");
            backdrop.classList.toggle("is-visible", isOpen);
            sidebarToggle.setAttribute("aria-expanded", String(isOpen));
        });
        backdrop?.addEventListener("click", closeSidebar);
        sidebar?.querySelectorAll(".user-nav-link").forEach((link) => {
            link.addEventListener("click", closeSidebar);
        });

        try {
            await refreshCsrf();
            await initLogout();
            if (page === "login" || page === "register" || page === "admin-login") {
                await initAuthForm();
            }
            if (page === "dashboard") await initDashboard();
            if (page === "services") await initServices();
            if (page === "book-token") await initBooking();
            if (page === "history") await initHistory();
            if (page === "live-queue") await initLiveQueue();
            if (page === "appointments") await initAppointments();
        } catch (error) {
            showRequestError(error);
        }
    });
})();
