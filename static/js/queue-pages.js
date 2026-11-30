(() => {
    "use strict";

    const page = document.body.dataset.page;
    let csrfToken = null;

    class PageRequestError extends Error {
        constructor(message, status) {
            super(message);
            this.status = status;
        }
    }

    function element(tag, className = "", text = "") {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== "") node.textContent = String(text);
        return node;
    }

    function showPageError(error) {
        const alert = document.getElementById("global-alert");
        if (!alert) return;
        alert.className = "alert alert-danger app-alert";
        alert.textContent = error.message || "The request could not be completed.";
        alert.classList.remove("d-none");
    }

    async function refreshCsrf() {
        const response = await fetch("/api/auth/csrf", {
            credentials: "same-origin",
            headers: { Accept: "application/json" },
        });
        const data = await response.json();
        if (!response.ok || !data.csrf_token) {
            throw new PageRequestError(data.message || "Could not start a secure session.", response.status);
        }
        csrfToken = data.csrf_token;
    }

    async function api(url, options = {}) {
        const method = (options.method || "GET").toUpperCase();
        const headers = new Headers({ Accept: "application/json" });
        if (options.body !== undefined) headers.set("Content-Type", "application/json");
        if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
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
            throw new PageRequestError("Unable to reach the server. Check your connection.", 0);
        }
        const data = await response.json();
        if (data.csrf_token) csrfToken = data.csrf_token;
        if (!response.ok) {
            if (response.status === 401 && ["counter-operator", "token-verification", "admin-analytics"].includes(page)) {
                window.location.assign("/admin/login");
            }
            throw new PageRequestError(data.message || "The request could not be completed.", response.status);
        }
        return data;
    }

    function statusBadge(status) {
        const accepted = new Set(["waiting", "serving", "completed", "skipped", "cancelled"]);
        const value = accepted.has(status) ? status : "unknown";
        return element("span", `status-badge status-${value}`, value);
    }

    function formatDateTime(value) {
        if (!value) return "—";
        const date = new Date(value);
        if (Number.isNaN(date.getTime())) return String(value);
        return new Intl.DateTimeFormat(undefined, {
            dateStyle: "medium",
            timeStyle: "medium",
        }).format(date);
    }

    function serviceOption(select, service, prefix = "") {
        const option = element("option", "", `${prefix}${service.service_code} · ${service.name}`);
        option.value = service.service_id;
        select.append(option);
    }

    async function initPublicDisplay() {
        const serviceSelect = document.getElementById("display-service-select");
        const serviceData = await api("/api/services");
        serviceData.services.forEach((service) => serviceOption(serviceSelect, service));

        let voiceSettings = {
            enabled: true,
            language: "en-IN",
            rate: 1,
            volume: 1,
            include_customer_name: false,
        };
        let muted = false;
        let soundEnabled = false;
        let announcementQueue = [];
        let announcing = false;
        const spokenEventKey = "queuewise-announced-events";
        const savedSpokenEvents = (() => {
            try {
                return new Set(JSON.parse(sessionStorage.getItem(spokenEventKey) || "[]"));
            } catch {
                return new Set();
            }
        })();

        const rememberSpokenEvent = (eventId) => {
            savedSpokenEvents.add(String(eventId));
            try {
                sessionStorage.setItem(
                    spokenEventKey,
                    JSON.stringify(Array.from(savedSpokenEvents).slice(-100)),
                );
            } catch {
                // Session storage is optional.
            }
        };

        const statusElement = document.getElementById("voice-status");
        const currentElement = document.getElementById("voice-current-announcement");
        const enableButton = document.getElementById("enable-voice-button");
        const muteButton = document.getElementById("mute-voice-button");
        const speechSupported = "speechSynthesis" in window && "SpeechSynthesisUtterance" in window;

        if (!speechSupported) {
            statusElement.textContent = "Speech unavailable in this browser";
            enableButton.classList.add("d-none");
        } else {
            enableButton.classList.remove("d-none");
            statusElement.textContent = "User interaction required to enable sound";
        }

        const findVoice = (language) => {
            const voices = window.speechSynthesis.getVoices();
            return voices.find((voice) => voice.lang && voice.lang.toLowerCase().startsWith(language.toLowerCase()))
                || voices.find((voice) => voice.lang && voice.lang.toLowerCase().startsWith(language.slice(0, 2).toLowerCase()))
                || null;
        };

        const speakNext = () => {
            if (!speechSupported || muted || !voiceSettings.enabled || announcing || !soundEnabled) {
                return;
            }
            const item = announcementQueue.shift();
            if (!item) return;
            announcing = true;
            const utterance = new SpeechSynthesisUtterance(item.text);
            utterance.lang = voiceSettings.language;
            utterance.rate = voiceSettings.rate;
            utterance.volume = voiceSettings.volume;
            const voice = findVoice(voiceSettings.language);
            if (voice) utterance.voice = voice;
            utterance.onend = () => {
                announcing = false;
                statusElement.textContent = "Speech ready";
                speakNext();
            };
            utterance.onerror = () => {
                announcing = false;
                statusElement.textContent = "Speech announcement could not be played";
                speakNext();
            };
            currentElement.textContent = item.text;
            statusElement.textContent = "Speaking announcement";
            window.speechSynthesis.speak(utterance);
        };

        enableButton.addEventListener("click", () => {
            if (!speechSupported) return;
            soundEnabled = true;
            enableButton.classList.add("d-none");
            statusElement.textContent = "Sound enabled";
            window.speechSynthesis.cancel();
            speakNext();
        });

        muteButton.addEventListener("click", () => {
            muted = !muted;
            muteButton.textContent = muted ? "Unmute" : "Mute";
            statusElement.textContent = muted ? "Announcements muted" : "Announcements unmuted";
            if (muted) {
                window.speechSynthesis.cancel();
                announcing = false;
                announcementQueue = [];
            } else {
                speakNext();
            }
        });

        function renderEntries(container, entries, emptyMessage, renderEntry) {
            container.replaceChildren();
            if (!entries.length) {
                container.append(element("div", "col-12", ""));
                container.lastElementChild.append(element("div", "content-card empty-state", emptyMessage));
                return;
            }
            entries.forEach((entry) => container.append(renderEntry(entry)));
        }

        function renderServing(token) {
            const column = element("div", "col-12 col-sm-6 col-xl-4");
            const card = element("article", "content-card public-serving-card");
            card.append(
                element("span", "eyebrow", token.service_name),
                element("strong", "public-token-number", `#${token.token_number}`),
                element("span", "public-counter-label", token.counter_name || `Counter ${token.counter_id}`),
            );
            column.append(card);
            return column;
        }

        function renderNext(token, index) {
            const column = element("div", "col-6 col-md-4 col-xl-2");
            const card = element("article", `content-card next-token-card${index === 0 ? " next-token-first" : ""}`);
            card.append(
                element("span", "eyebrow", token.service_name),
                element("strong", "next-token-number", `#${token.token_number}`),
                element("span", "priority-badge", token.priority_type),
            );
            column.append(card);
            return column;
        }

        async function refresh() {
            const query = serviceSelect.value ? `?service_id=${encodeURIComponent(serviceSelect.value)}` : "";
            const data = await api(`/api/queue/display${query}`);
            try {
                const voiceData = await api("/api/queue/voice/events?limit=10");
                voiceSettings = {
                    enabled: voiceData.enabled,
                    language: voiceData.language,
                    rate: voiceData.rate,
                    volume: voiceData.volume,
                    include_customer_name: voiceData.include_customer_name,
                };

                const historyBody = document.getElementById("voice-history-body");
                historyBody.replaceChildren();
                if (!voiceData.events.length) {
                    const row = element("tr");
                    const cell = element("td", "table-loading", "No recent announcements.");
                    cell.colSpan = 4;
                    row.append(cell);
                    historyBody.append(row);
                } else {
                    voiceData.events.forEach((event) => {
                        const row = element("tr");
                        row.append(
                            element("td", "fw-semibold", `#${event.token_number}`),
                            element("td", "", event.counter_name || `Counter ${event.counter_id}`),
                            element("td", "", formatDateTime(event.changed_at)),
                            element("td", "", event.status),
                        );
                        historyBody.append(row);
                    });
                }

                const newestEvent = voiceData.events[0];
                if (
                    voiceSettings.enabled
                    && newestEvent
                    && !savedSpokenEvents.has(String(newestEvent.event_id))
                ) {
                    const counterLabel = newestEvent.counter_name
                        || (newestEvent.counter_code ? `Counter ${newestEvent.counter_code}` : `Counter ${newestEvent.counter_id}`);
                    const text = voiceSettings.language === "hi-IN"
                        ? `टोकन संख्या ${newestEvent.token_number}, कृपया ${counterLabel} पर जाएँ।`
                        : `Token number ${newestEvent.token_number}, please proceed to ${counterLabel}.`;
                    announcementQueue.push({ eventId: newestEvent.event_id, text });
                    rememberSpokenEvent(newestEvent.event_id);
                    speakNext();
                }
            } catch (error) {
                statusElement.textContent = "Voice event status could not be refreshed";
            }
            renderEntries(
                document.getElementById("display-serving"),
                data.currently_serving,
                "No tokens are being served right now.",
                renderServing,
            );
            renderEntries(
                document.getElementById("display-next"),
                data.next_tokens,
                "There are no tokens waiting.",
                renderNext,
            );
            document.getElementById("display-waiting-total").textContent = data.waiting_total;
            const waitingBody = document.getElementById("display-waiting-body");
            waitingBody.replaceChildren();
            if (!data.waiting_queue.length) {
                const row = element("tr");
                const cell = element("td", "table-loading", "No waiting tokens.");
                cell.colSpan = 4;
                row.append(cell);
                waitingBody.append(row);
            } else {
                data.waiting_queue.forEach((token) => {
                    const row = element("tr");
                    row.append(
                        element("td", "fw-semibold", `#${token.token_number}`),
                        element("td", "", token.service_name),
                    );
                    const priority = element("td");
                    priority.append(element("span", `priority-badge priority-${token.priority_type}`, token.priority_type));
                    const status = element("td");
                    status.append(statusBadge("waiting"));
                    row.append(priority, status);
                    waitingBody.append(row);
                });
            }
            const announcements = document.getElementById("queue-announcements");
            announcements.replaceChildren();
            data.announcements.forEach((message) => announcements.append(element("span", "announcement-item", message)));
            document.getElementById("display-updated-at").textContent = new Intl.DateTimeFormat(undefined, {
                hour: "numeric",
                minute: "2-digit",
                second: "2-digit",
            }).format(new Date());
        }

        serviceSelect.addEventListener("change", () => refresh().catch(showPageError));
        await refresh();
        const timer = window.setInterval(() => refresh().catch(showPageError), 10000);
        window.addEventListener("pagehide", () => window.clearInterval(timer), { once: true });
    }

    async function initCounterOperator() {
        const serviceSelect = document.getElementById("operator-service");
        const counterSelect = document.getElementById("operator-counter");
        const callButton = document.getElementById("operator-call-next");
        let currentToken = null;
        let counters = [];

        const [serviceData, counterData] = await Promise.all([
            api("/api/services/admin"),
            api("/api/counters/admin"),
        ]);
        serviceData.services.filter((service) => service.is_active).forEach((service) => serviceOption(serviceSelect, service));
        counters = counterData.counters;

        function updateCounterSelect() {
            counterSelect.replaceChildren(element("option", "", "Choose a counter"));
            const available = counters.filter((counter) => counter.is_active && String(counter.service_id) === serviceSelect.value);
            available.forEach((counter) => {
                const option = element("option", "", `${counter.counter_code} · ${counter.name}`);
                option.value = counter.counter_id;
                counterSelect.append(option);
            });
            counterSelect.disabled = available.length === 0;
            callButton.disabled = available.length === 0;
            if (available.length === 1) counterSelect.value = available[0].counter_id;
        }

        function setActionAvailability(enabled) {
            ["operator-recall", "operator-complete", "operator-skip"].forEach((id) => {
                document.getElementById(id).disabled = !enabled;
            });
        }

        function renderWaiting(tokens) {
            const container = document.getElementById("operator-waiting-list");
            const total = document.getElementById("operator-waiting-total");
            total.textContent = tokens.length;
            container.replaceChildren();
            if (!tokens.length) {
                container.append(element("div", "empty-state", "No tokens are waiting for this service."));
                return;
            }
            tokens.slice(0, 10).forEach((token) => {
                const row = element("div", "operator-waiting-row");
                const tokenInfo = element("div", "operator-waiting-token");
                tokenInfo.append(
                    element("strong", "", `#${token.token_number}`),
                    element("span", "token-meta", token.service_name),
                );
                row.append(tokenInfo, element("span", `priority-badge priority-${token.priority_type}`, token.priority_type));
                container.append(row);
            });
        }

        async function refreshQueue() {
            if (!serviceSelect.value) return;
            const [servingData, waitingData] = await Promise.all([
                api(`/api/queue?${new URLSearchParams({ service_id: serviceSelect.value, status: "serving", limit: "100" })}`),
                api(`/api/queue?${new URLSearchParams({ service_id: serviceSelect.value, status: "waiting", limit: "100" })}`),
            ]);
            const assignedCounter = counterSelect.value;
            currentToken = servingData.tokens.find((token) => String(token.counter_id) === assignedCounter) || null;
            const number = document.getElementById("operator-current-token");
            const meta = document.getElementById("operator-current-meta");
            if (currentToken) {
                number.textContent = `#${currentToken.token_number}`;
                meta.textContent = `${currentToken.service_name} · ${currentToken.counter_name || `Counter ${currentToken.counter_id}`}`;
            } else {
                number.textContent = "—";
                meta.textContent = assignedCounter ? "No token is being served at this counter." : "Choose a counter to see its current token.";
            }
            setActionAvailability(Boolean(currentToken));
            renderWaiting(waitingData.tokens);
            callButton.disabled = !serviceSelect.value || !counterSelect.value || Boolean(currentToken);
        }

        async function updateStatus(status) {
            if (!currentToken) return;
            await api(`/api/queue/tokens/${currentToken.token_id}/status`, {
                method: "PATCH",
                body: { status },
            });
            await refreshQueue();
        }

        serviceSelect.addEventListener("change", () => {
            updateCounterSelect();
            refreshQueue().catch(showPageError);
        });
        counterSelect.addEventListener("change", () => refreshQueue().catch(showPageError));
        callButton.addEventListener("click", async () => {
            if (!serviceSelect.value || !counterSelect.value) return;
            callButton.disabled = true;
            try {
                await api("/api/queue/next", {
                    method: "POST",
                    body: { service_id: Number(serviceSelect.value), counter_id: Number(counterSelect.value) },
                });
                await refreshQueue();
            } catch (error) {
                showPageError(error);
            } finally {
                callButton.disabled = !serviceSelect.value || !counterSelect.value || Boolean(currentToken);
            }
        });
        document.getElementById("operator-recall").addEventListener("click", async () => {
            if (!currentToken) return;
            try {
                await api(`/api/queue/tokens/${currentToken.token_id}/recall`, { method: "POST", body: {} });
                await refreshQueue();
            } catch (error) { showPageError(error); }
        });
        document.getElementById("operator-complete").addEventListener("click", () => updateStatus("completed").catch(showPageError));
        document.getElementById("operator-skip").addEventListener("click", () => updateStatus("skipped").catch(showPageError));

        const timer = window.setInterval(() => refreshQueue().catch(showPageError), 10000);
        window.addEventListener("pagehide", () => window.clearInterval(timer), { once: true });
    }

    async function initTokenVerification() {
        const input = document.getElementById("verification-reference");
        const form = document.getElementById("verification-form");
        const submit = document.getElementById("verification-submit");
        const result = document.getElementById("verification-result");
        const video = document.getElementById("verification-video");
        const placeholder = document.getElementById("verification-camera-placeholder");
        const toggle = document.getElementById("verification-camera-toggle");
        let stream = null;
        let scanFrame = null;

        function stopScanner() {
            if (scanFrame !== null) window.cancelAnimationFrame(scanFrame);
            scanFrame = null;
            stream?.getTracks().forEach((track) => track.stop());
            stream = null;
            video.srcObject = null;
            video.classList.add("d-none");
            placeholder.classList.remove("d-none");
            toggle.textContent = "Start camera scanner";
        }

        async function verify(reference) {
            submit.disabled = true;
            result.replaceChildren();
            try {
                const data = await api("/api/queue/verify", {
                    method: "POST",
                    body: { verification_reference: reference },
                });
                const card = element("div", "verification-result-card verification-valid");
                card.append(
                    element("span", "eyebrow", "TOKEN VERIFIED"),
                    element("strong", "verification-token-number", `#${data.token.token_number}`),
                    element("span", "", `${data.token.service_name} · ${data.token.token_date}`),
                );
                const details = element("div", "verification-token-details");
                details.append(statusBadge(data.token.status), element("span", "", data.token.counter_name || "Not assigned"));
                card.append(details);
                result.append(card);
                input.value = "";
            } catch (error) {
                const card = element("div", "verification-result-card verification-invalid", error.message);
                result.append(card);
            } finally {
                submit.disabled = false;
            }
        }

        form.addEventListener("submit", (event) => {
            event.preventDefault();
            if (input.value.trim()) verify(input.value.trim());
        });
        async function scan(detector) {
            if (!stream) return;
            try {
                const codes = await detector.detect(video);
                if (!stream) return;
                if (codes.length) {
                    const value = codes[0].rawValue;
                    stopScanner();
                    input.value = value;
                    await verify(value);
                    return;
                }
            } catch {
                stopScanner();
                showPageError(new PageRequestError("The camera scanner stopped. Enter the reference manually."));
                return;
            }
            scanFrame = window.requestAnimationFrame(() => scan(detector));
        }

        toggle.addEventListener("click", async () => {
            if (stream) {
                stopScanner();
                return;
            }
            if (!window.BarcodeDetector || !navigator.mediaDevices?.getUserMedia) {
                showPageError(new PageRequestError("Camera scanning is unavailable in this browser. You can enter the reference manually."));
                return;
            }
            try {
                const detector = new window.BarcodeDetector({ formats: ["qr_code"] });
                stream = await navigator.mediaDevices.getUserMedia({
                    video: { facingMode: { ideal: "environment" } },
                    audio: false,
                });
                video.srcObject = stream;
                video.classList.remove("d-none");
                placeholder.classList.add("d-none");
                toggle.textContent = "Stop camera scanner";
                await video.play();
                scan(detector);
            } catch {
                stopScanner();
                showPageError(new PageRequestError("Could not start the camera. Check browser permission and HTTPS or localhost."));
            }
        });
        window.addEventListener("pagehide", stopScanner, { once: true });
    }

    async function initServiceInformation() {
        const container = document.getElementById("service-information-list");
        const data = await api("/api/services");
        container.replaceChildren();
        if (!data.services.length) {
            container.append(element("div", "col-12", ""));
            container.lastElementChild.append(element("div", "content-card empty-state", "No services are available right now."));
            return;
        }
        data.services.forEach((service) => {
            const column = element("div", "col-12 col-md-6 col-xl-4");
            const card = element("article", "content-card service-info-card");
            card.append(
                element("span", "service-icon", service.service_code.slice(0, 1)),
                element("span", "eyebrow d-block mt-3", service.service_code),
                element("h2", "card-title mt-2", service.name),
                element("p", "page-subtitle service-description mt-2", service.description || "Visit this desk for assistance."),
            );
            const isAuthenticated = document.body.dataset.authenticated === "true";
            const link = element("a", "btn btn-outline-brand w-100 mt-3", isAuthenticated ? "Book this service" : "Sign in to book");
            link.href = isAuthenticated
                ? `/book-token?service_id=${encodeURIComponent(service.service_id)}`
                : "/register";
            card.append(link);
            column.append(card);
            container.append(column);
        });
    }

    async function initAnalytics() {
        const reportPeriod = document.getElementById("analytics-period");
        const charts = {};
        const today = new Date();
        const formatDate = (date) => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;

        async function refresh() {
            const toDate = formatDate(today);
            const fromDate = reportPeriod.value === "monthly"
                ? formatDate(new Date(today.getFullYear(), today.getMonth(), 1))
                : toDate;
            const [summary, report] = await Promise.all([
                api("/api/admin/summary"),
                api(`/api/reports?${new URLSearchParams({ from_date: fromDate, to_date: toDate })}`),
            ]);
            document.getElementById("analytics-total").textContent = report.totals.total;
            document.getElementById("analytics-waiting").textContent = report.totals.waiting;
            document.getElementById("analytics-completed").textContent = report.totals.completed;
            document.getElementById("analytics-cancelled").textContent = report.totals.cancelled;
            document.getElementById("analytics-date-range").textContent = `${report.from_date} to ${report.to_date}`;

            const services = report.services || [];
            const serviceRows = document.getElementById("analytics-service-body");
            serviceRows.replaceChildren();
            services.forEach((service) => {
                const row = element("tr");
                row.append(
                    element("td", "fw-semibold", service.name),
                    element("td", "", service.total),
                    element("td", "", service.waiting),
                    element("td", "", service.completed),
                    element("td", "", service.average_wait_minutes === null ? "—" : `${service.average_wait_minutes} min`),
                    element("td", "", service.average_service_minutes === null ? "—" : `${service.average_service_minutes} min`),
                );
                serviceRows.append(row);
            });
            if (!services.length) {
                const row = element("tr");
                const cell = element("td", "table-loading", "No service records for this period.");
                cell.colSpan = 6;
                row.append(cell);
                serviceRows.append(row);
            }

            const makeChart = (key, canvasId, config) => {
                if (!window.Chart) return;
                charts[key]?.destroy();
                charts[key] = new window.Chart(document.getElementById(canvasId), config);
            };
            makeChart("services", "analytics-service-chart", {
                type: "bar",
                data: {
                    labels: services.map((service) => service.name),
                    datasets: [{
                        label: "Tokens",
                        data: services.map((service) => service.total),
                        backgroundColor: "#2b67ca",
                        borderRadius: 5,
                    }],
                },
                options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } },
            });
            makeChart("statuses", "analytics-status-chart", {
                type: "doughnut",
                data: {
                    labels: ["Waiting", "Serving", "Completed", "Cancelled", "Skipped"],
                    datasets: [{
                        data: [report.totals.waiting, report.totals.serving, report.totals.completed, report.totals.cancelled, report.totals.skipped],
                        backgroundColor: ["#e9b64d", "#2563d9", "#53ae84", "#d56b78", "#8b9bb1"],
                        borderWidth: 0,
                    }],
                },
                options: { responsive: true, maintainAspectRatio: false, cutout: "68%" },
            });
            void summary;
        }

        const advancedForm = document.getElementById("advanced-analytics-filter-form");
        const advancedPeriod = document.getElementById("analytics-period-advanced");
        const fromInput = document.getElementById("analytics-from");
        const toInput = document.getElementById("analytics-to");
        const serviceSelect = document.getElementById("analytics-service");

        const serviceData = await api("/api/services");
        serviceData.services.forEach((service) => {
            const option = element("option", "", `${service.service_code} · ${service.name}`);
            option.value = service.service_id;
            serviceSelect.append(option);
        });

        function exportParams() {
            const params = new URLSearchParams();
            const from = fromInput.value;
            const to = toInput.value;
            if (from && to) {
                params.set("from_date", from);
                params.set("to_date", to);
            } else {
                params.set("period", advancedPeriod.value);
            }
            if (serviceSelect.value) params.set("service_id", serviceSelect.value);
            return params;
        }

        function updateExportLinks() {
            const params = exportParams();
            ["csv", "excel", "pdf"].forEach((format) => {
                document.getElementById(`analytics-export-${format}`).href =
                    `/api/reports/export/${format}?${params}`;
            });
        }

        advancedForm.addEventListener("submit", async (event) => {
            event.preventDefault();
            updateExportLinks();
            try {
                const params = exportParams();
                const data = await api(`/api/reports/advanced?${params}`);
                document.getElementById("analytics-total").textContent =
                    data.dashboard.total_tokens;
                document.getElementById("analytics-waiting").textContent =
                    data.dashboard.waiting_customers;
                document.getElementById("analytics-completed").textContent =
                    data.dashboard.customers_served;
                document.getElementById("analytics-cancelled").textContent =
                    data.dashboard.cancelled_tokens;
                document.getElementById("analytics-date-range").textContent =
                    `${data.from_date} to ${data.to_date}`;

                const makeChart = (key, canvasId, config) => {
                    if (!window.Chart) return;
                    charts[key]?.destroy();
                    charts[key] = new window.Chart(document.getElementById(canvasId), config);
                };
                makeChart("advancedDaily", "analytics-service-chart", {
                    type: "bar",
                    data: {
                        labels: data.daily.map((row) => row.date),
                        datasets: [
                            { label: "Generated", data: data.daily.map((row) => row.total), backgroundColor: "#2b67ca" },
                            { label: "Completed", data: data.daily.map((row) => row.completed), backgroundColor: "#53ae84" },
                            { label: "Cancelled", data: data.daily.map((row) => row.cancelled), backgroundColor: "#d56b78" },
                        ],
                    },
                    options: { responsive: true, maintainAspectRatio: false },
                });
                makeChart("advancedPeak", "analytics-status-chart", {
                    type: "bar",
                    data: {
                        labels: data.peak_hours.map((row) => `${row.hour}:00`),
                        datasets: [{ label: "Tokens", data: data.peak_hours.map((row) => row.total), backgroundColor: "#e9b64d" }],
                    },
                    options: { responsive: true, maintainAspectRatio: false },
                });

                const serviceRows = document.getElementById("analytics-service-body");
                serviceRows.replaceChildren();
                data.services.forEach((service) => {
                    const row = element("tr");
                    row.append(
                        element("td", "fw-semibold", service.name),
                        element("td", "", service.total),
                        element("td", "", "—"),
                        element("td", "", service.completed),
                        element("td", "", service.average_wait_minutes === null ? "—" : `${service.average_wait_minutes} min`),
                        element("td", "", service.average_service_minutes === null ? "—" : `${service.average_service_minutes} min`),
                    );
                    serviceRows.append(row);
                });
            } catch (error) {
                showPageError(error);
            }
        });

        reportPeriod.addEventListener("change", () => refresh().catch(showPageError));
        await refresh();
    }

    document.addEventListener("DOMContentLoaded", async () => {
        try {
            if (["counter-operator", "token-verification", "admin-analytics"].includes(page)) {
                await refreshCsrf();
            }
            if (page === "live-display") await initPublicDisplay();
            if (page === "counter-operator") await initCounterOperator();
            if (page === "token-verification") await initTokenVerification();
            if (page === "service-info") await initServiceInformation();
            if (page === "admin-analytics") await initAnalytics();
        } catch (error) {
            showPageError(error);
        }
    });
})();