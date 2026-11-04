const searchInput = document.querySelector("#client-search");
const rows = [...document.querySelectorAll("#client-rows tr[data-name]")];
const trailButtons = [...document.querySelectorAll("[data-trail-filter]")];
const noResults = document.querySelector("#no-results");
const simulateButton = document.querySelector("#simulate-today");
const historyList = document.querySelector("#history-list");
const historyFeedback = document.querySelector("#history-feedback");
const historyTotal = document.querySelector("#history-total");
const historyMore = document.querySelector("#history-more");
let selectedTrail = "";
let historyOffset = 0;
const historyPageSize = 20;

const trailLabels = {
    high_value: "Alto valor",
    volume: "Compra em quantidade",
    incentive: "Incentivo",
    young: "Público jovem",
    general: "Geral",
};

function updateClientList() {
    const query = searchInput.value.trim().toLocaleLowerCase("pt-BR");
    let visibleRows = 0;

    for (const row of rows) {
        const matchesName = row.dataset.name.includes(query);
        const matchesTrail = !selectedTrail || row.dataset.trail === selectedTrail;
        const visible = matchesName && matchesTrail;
        row.hidden = !visible;
        visibleRows += Number(visible);
    }

    noResults.hidden = visibleRows > 0 || rows.length === 0;
}

searchInput?.addEventListener("input", updateClientList);

for (const button of trailButtons) {
    button.addEventListener("click", () => {
        const wasSelected = button.getAttribute("aria-pressed") === "true";
        selectedTrail = wasSelected ? "" : button.dataset.trailFilter;

        for (const candidate of trailButtons) {
            candidate.setAttribute(
                "aria-pressed",
                String(!wasSelected && candidate === button),
            );
        }

        updateClientList();
        document.querySelector("#clientes").scrollIntoView({ behavior: "smooth" });
    });
}

function setHistoryFeedback(message, isError = false) {
    historyFeedback.textContent = message;
    historyFeedback.classList.toggle("error", isError);
}

function renderHistoryItem(entry) {
    const item = document.createElement("article");
    item.className = "history-item";

    const main = document.createElement("div");
    main.className = "history-main";
    const client = document.createElement("strong");
    client.className = "history-client";
    client.textContent = entry.client_name;
    const message = document.createElement("p");
    message.textContent = entry.message;
    main.append(client, message);

    const metadata = document.createElement("div");
    metadata.className = "history-meta";
    const trail = document.createElement("span");
    trail.className = `trail-pill pill-${entry.trail}`;
    trail.textContent = trailLabels[entry.trail] || entry.trail;
    const date = document.createElement("time");
    date.dateTime = entry.simulated_at;
    date.textContent = new Intl.DateTimeFormat("pt-BR", {
        dateStyle: "short",
        timeStyle: "short",
    }).format(new Date(entry.simulated_at));
    metadata.append(trail, date);
    item.append(main, metadata);

    if (entry.request) {
        const details = document.createElement("details");
        const summary = document.createElement("summary");
        summary.textContent = "Requisição registrada";
        const snapshot = document.createElement("pre");
        snapshot.textContent = JSON.stringify(entry.request, null, 2);
        details.append(summary, snapshot);
        item.append(details);
    }

    return item;
}

async function loadHistory(append = false) {
    const offset = append ? historyOffset : 0;
    const response = await fetch(`/api/simulations?limit=${historyPageSize}&offset=${offset}`);
    const result = await response.json();
    if (!response.ok) {
        throw new Error(result.error || "Não foi possível carregar o histórico.");
    }

    if (!append) {
        historyList.replaceChildren();
        historyOffset = 0;
    }
    if (result.items.length === 0 && !append) {
        const empty = document.createElement("div");
        empty.className = "history-empty";
        empty.textContent = "Nenhuma simulação registrada ainda.";
        historyList.append(empty);
    } else {
        for (const entry of result.items) {
            historyList.append(renderHistoryItem(entry));
        }
    }

    historyOffset += result.items.length;
    historyTotal.textContent = `${result.total} ${result.total === 1 ? "registro" : "registros"}`;
    historyMore.hidden = historyOffset >= result.total;
}

async function simulateTodayMessages() {
    simulateButton.disabled = true;
    simulateButton.textContent = "Registrando…";
    setHistoryFeedback("");

    try {
        const response = await fetch("/api/simulations/today", {
            method: "POST",
        });
        const result = await response.json();
        if (!response.ok) {
            throw new Error(result.error || "Não foi possível registrar as simulações.");
        }
        await loadHistory();
        setHistoryFeedback(
            result.created
                ? `${result.created} simulações registradas para hoje. Nenhuma mensagem foi enviada.`
                : "Nenhuma simulação nova para hoje.",
        );
        document.querySelector("#historico").scrollIntoView({ behavior: "smooth" });
    } catch (error) {
        setHistoryFeedback(error.message, true);
    } finally {
        simulateButton.disabled = false;
        simulateButton.textContent = "Simular envios de hoje";
    }
}

simulateButton?.addEventListener("click", simulateTodayMessages);
historyMore?.addEventListener("click", async () => {
    historyMore.disabled = true;
    try {
        await loadHistory(true);
    } catch (error) {
        setHistoryFeedback(error.message, true);
    } finally {
        historyMore.disabled = false;
    }
});

loadHistory().catch((error) => setHistoryFeedback(error.message, true));
