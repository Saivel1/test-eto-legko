const streamsList = document.getElementById("streams-list");
const fetchKtBtn = document.getElementById("fetch-kt-btn");
const clearBtn = document.getElementById("clear-btn");
const pushKtBtn = document.getElementById("push-kt-btn");

let cachedStreams = [];
let cachedOfferNames = new Map();
let cachedOffers = [];

function offersStateKey(streamId) {
    return `stream_offers_state_${streamId}`;
}

function getOffersState(streamId) {
    const raw = localStorage.getItem(offersStateKey(streamId));
    if (!raw) {
        return null;
    }
    try {
        return JSON.parse(raw);
    } catch {
        return null;
    }
}

function setOffersState(streamId, state) {
    localStorage.setItem(offersStateKey(streamId), JSON.stringify(state));
}

function clearAllOffersState() {
    const keysToRemove = [];
    for (let i = 0; i < localStorage.length; i++) {
        const key = localStorage.key(i);
        if (key && key.startsWith("stream_offers_state_")) {
            keysToRemove.push(key);
        }
    }
    keysToRemove.forEach((key) => localStorage.removeItem(key));
}

function unpushedChangesKey() {
    return `unpushed_changes_campaign_${window.CAMPAIGN_ID}`;
}

function hasUnpushedChanges() {
    return localStorage.getItem(unpushedChangesKey()) === "1";
}

function setUnpushedChanges(value) {
    if (value) {
        localStorage.setItem(unpushedChangesKey(), "1");
    } else {
        localStorage.removeItem(unpushedChangesKey());
    }
}

function defaultOffersState(stream, offerNames) {
    return stream.offers.map((offer) => ({
        offerId: offer.offer_id,
        offerName: offerNames.get(offer.offer_id) ?? `Оффер #${offer.offer_id}`,
        share: offer.share,
        pinned: Boolean(offer.pinned),
        pending: false,
        archived: Boolean(offer.archived),
    }));
}

function ensureOffersState(stream, offerNames) {
    let state = getOffersState(stream.id);
    if (!state) {
        state = defaultOffersState(stream, offerNames);
        setOffersState(stream.id, state);
    }
    return state;
}

function getDisplayOffers(stream, offerNames) {
    return getOffersState(stream.id) ?? defaultOffersState(stream, offerNames);
}

function togglePinned(stream, offerNames, index) {
    const state = ensureOffersState(stream, offerNames);
    if (state[index]) {
        state[index].pinned = !state[index].pinned;
        setOffersState(stream.id, state);
    }
}

async function recalculate(stream, state) {
    const payload = state.map((o) => ({
        name: o.offerName,
        offer_id: o.offerId,
        share: o.share,
        pinned: o.pinned,
        archived: o.archived,
    }));

    const response = await fetch("/api/v1/campaigns/calculate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
    });

    const data = await response.json();

    if (!response.ok) {
        throw new Error(typeof data.detail === "string" ? data.detail : JSON.stringify(data));
    }

    data.forEach((updated, index) => {
        state[index].share = updated.share;
    });

    setOffersState(stream.id, state);
}

async function addOfferAndRecalculate(stream, offerNames, offerId, offerName) {
    const state = ensureOffersState(stream, offerNames);
    state.push({ offerId, offerName, share: 0, pinned: false, pending: true, archived: false });
    await recalculate(stream, state);
    setUnpushedChanges(true);
}

async function removeOfferAndRecalculate(stream, index) {
    const state = getOffersState(stream.id);
    if (!state || !state[index] || !state[index].pending) {
        return;
    }
    state.splice(index, 1);

    if (state.length === 0) {
        setOffersState(stream.id, state);
        setUnpushedChanges(true);
        return;
    }

    await recalculate(stream, state);
    setUnpushedChanges(true);
}

async function archiveOfferAndRecalculate(stream, offerNames, index) {
    const state = ensureOffersState(stream, offerNames);
    if (!state[index] || state[index].pending) {
        return;
    }
    state[index].archived = true;
    await recalculate(stream, state);
    setUnpushedChanges(true);
}

async function bringBackOfferAndRecalculate(stream, offerNames, index) {
    const state = ensureOffersState(stream, offerNames);
    if (!state[index] || !state[index].archived) {
        return;
    }
    state[index].archived = false;
    await recalculate(stream, state);
    setUnpushedChanges(true);
}

async function clearPendingAndRecalculate(stream) {
    const state = getOffersState(stream.id);
    if (!state) {
        return;
    }
    const filtered = state.filter((o) => !o.pending);
    filtered.forEach((o) => {
        o.archived = false;
    });

    if (filtered.length === 0) {
        setOffersState(stream.id, filtered);
        return;
    }

    await recalculate(stream, filtered);
}

async function clearAllPending() {
    const withOffers = cachedStreams.filter((stream) => stream.offers && stream.offers.length > 0);
    for (const stream of withOffers) {
        await clearPendingAndRecalculate(stream);
    }
}

async function pushStreamToKT(stream, state) {
    const payload = state.map((o) => ({
        offer_id: o.offerId,
        share: o.share,
        pinned: o.pinned,
        archived: o.archived,
    }));

    const response = await fetch(`/api/v1/campaigns/offers?id=${stream.id}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
    });

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
        throw new Error(typeof data.detail === "string" ? data.detail : JSON.stringify(data));
    }
}

async function pushAllPending() {
    const withOffers = cachedStreams.filter((stream) => stream.offers && stream.offers.length > 0);
    for (const stream of withOffers) {
        const state = getOffersState(stream.id);
        if (state) {
            await pushStreamToKT(stream, state);
        }
    }
}

function updateToolbarVisibility() {
    const pending = hasUnpushedChanges();
    clearBtn.hidden = !pending;
    pushKtBtn.hidden = !pending;
}

function buildAddOffer(offers, offerNames, targetStream) {
    const wrapper = document.createElement("div");
    wrapper.className = "add-offer";

    const usedOfferIds = new Set(
        targetStream ? getDisplayOffers(targetStream, offerNames).map((entry) => entry.offerId) : []
    );
    const availableOffers = offers.filter((offer) => !usedOfferIds.has(offer.id));
    const canAdd = Boolean(targetStream) && availableOffers.length > 0;

    const datalistId = "add-offer-datalist";
    const input = document.createElement("input");
    input.type = "text";
    input.className = "add-offer__input";
    input.placeholder = canAdd ? "Название оффера" : "Нет доступных офферов";
    input.autocomplete = "off";
    input.setAttribute("list", datalistId);
    input.disabled = !canAdd;

    const datalist = document.createElement("datalist");
    datalist.id = datalistId;
    for (const offer of availableOffers) {
        const option = document.createElement("option");
        option.value = offer.name;
        datalist.appendChild(option);
    }

    const button = document.createElement("button");
    button.type = "button";
    button.className = "add-offer__button";
    button.textContent = "Добавить";
    button.disabled = !canAdd;
    button.addEventListener("click", async () => {
        if (!targetStream) {
            return;
        }
        const typedName = input.value.trim();
        if (!typedName) {
            return;
        }
        const matchedOffer = availableOffers.find(
            (offer) => offer.name.toLowerCase() === typedName.toLowerCase()
        );
        if (!matchedOffer) {
            alert(`Оффер "${typedName}" не найден среди доступных`);
            return;
        }

        button.disabled = true;
        try {
            await addOfferAndRecalculate(targetStream, offerNames, matchedOffer.id, matchedOffer.name);
            renderStreams(cachedStreams, cachedOfferNames, cachedOffers);
        } catch (error) {
            alert(`Не удалось пересчитать доли: ${error.message}`);
            button.disabled = false;
        }
    });

    wrapper.appendChild(input);
    wrapper.appendChild(datalist);
    wrapper.appendChild(button);

    return wrapper;
}

function buildOffersTable(stream, offerNames) {
    const table = document.createElement("table");
    table.className = "stream-item__offers-table";

    const thead = document.createElement("thead");
    thead.innerHTML = "<tr><th>Оффер</th><th>Share</th><th>Pin</th><th></th></tr>";
    table.appendChild(thead);

    const tbody = document.createElement("tbody");

    getDisplayOffers(stream, offerNames).forEach((entry, index) => {
        const row = document.createElement("tr");
        if (entry.pending) {
            row.className = "stream-item__offers-row--pending";
        } else if (entry.archived) {
            row.className = "stream-item__offers-row--archived";
        }

        const nameCell = document.createElement("td");
        nameCell.textContent = entry.offerName;
        row.appendChild(nameCell);

        const shareCell = document.createElement("td");
        shareCell.className = "stream-item__share";
        shareCell.textContent = `${entry.share}%`;
        row.appendChild(shareCell);

        const pinCell = document.createElement("td");
        pinCell.className = "stream-item__pin-cell";
        const pinCheckbox = document.createElement("input");
        pinCheckbox.type = "checkbox";
        pinCheckbox.checked = entry.pinned;
        pinCheckbox.disabled = entry.archived;
        pinCheckbox.setAttribute(
            "aria-label",
            entry.pinned ? `Открепить ${entry.offerName}` : `Закрепить ${entry.offerName}`
        );
        pinCheckbox.addEventListener("change", () => {
            togglePinned(stream, offerNames, index);
            renderStreams(cachedStreams, cachedOfferNames, cachedOffers);
        });
        pinCell.appendChild(pinCheckbox);
        row.appendChild(pinCell);

        const actionCell = document.createElement("td");
        const removeBtn = document.createElement("button");
        removeBtn.type = "button";
        removeBtn.className = "stream-item__offer-remove";
        if (entry.archived) {
            removeBtn.textContent = "Bring back";
            removeBtn.setAttribute("aria-label", `Вернуть ${entry.offerName}`);
            removeBtn.addEventListener("click", async () => {
                removeBtn.disabled = true;
                try {
                    await bringBackOfferAndRecalculate(stream, offerNames, index);
                    renderStreams(cachedStreams, cachedOfferNames, cachedOffers);
                } catch (error) {
                    alert(`Не удалось пересчитать доли: ${error.message}`);
                    removeBtn.disabled = false;
                }
            });
        } else {
            removeBtn.textContent = "Удалить";
            removeBtn.setAttribute("aria-label", `Удалить ${entry.offerName}`);
            removeBtn.addEventListener("click", async () => {
                removeBtn.disabled = true;
                try {
                    if (entry.pending) {
                        await removeOfferAndRecalculate(stream, index);
                    } else {
                        await archiveOfferAndRecalculate(stream, offerNames, index);
                    }
                    renderStreams(cachedStreams, cachedOfferNames, cachedOffers);
                } catch (error) {
                    alert(`Не удалось пересчитать доли: ${error.message}`);
                    removeBtn.disabled = false;
                }
            });
        }
        actionCell.appendChild(removeBtn);
        row.appendChild(actionCell);

        tbody.appendChild(row);
    });

    table.appendChild(tbody);

    return table;
}

function renderStreams(streams, offerNames, offers) {
    streamsList.innerHTML = "";

    if (streams.length === 0) {
        const empty = document.createElement("p");
        empty.className = "streams-list__empty";
        empty.textContent = "Стримы не найдены";
        streamsList.appendChild(empty);
        updateToolbarVisibility();
        return;
    }

    const withOffers = streams.filter((stream) => stream.offers && stream.offers.length > 0);
    const withoutOffers = streams.filter((stream) => !stream.offers || stream.offers.length === 0);

    for (const stream of withOffers) {
        const item = document.createElement("div");
        item.className = "stream-item";

        const name = document.createElement("div");
        name.className = "stream-item__name";
        name.textContent = stream.name;
        item.appendChild(name);
        item.appendChild(buildOffersTable(stream, offerNames));

        streamsList.appendChild(item);
    }

    streamsList.appendChild(buildAddOffer(offers, offerNames, withOffers[withOffers.length - 1]));

    for (const stream of withoutOffers) {
        const line = document.createElement("p");
        line.className = "stream-line";
        line.textContent = stream.name;
        streamsList.appendChild(line);
    }

    updateToolbarVisibility();
}

async function loadStreams() {
    try {
        const [streamsResponse, defaultsResponse] = await Promise.all([
            fetch(`/api/v1/campaigns/offers?id=${window.CAMPAIGN_ID}`),
            fetch("/api/v1/campaigns/defaults"),
        ]);

        const streamsData = await streamsResponse.json();

        if (!streamsResponse.ok) {
            streamsList.innerHTML = "";
            const error = document.createElement("p");
            error.className = "streams-list__empty";
            error.textContent = `Ошибка: ${JSON.stringify(streamsData.detail ?? streamsData)}`;
            streamsList.appendChild(error);
            return;
        }

        const offerNames = new Map();
        let offers = [];
        if (defaultsResponse.ok) {
            const defaultsData = await defaultsResponse.json();
            offers = defaultsData.offers;
            for (const offer of offers) {
                offerNames.set(offer.id, offer.name);
            }
        }

        cachedStreams = streamsData;
        cachedOfferNames = offerNames;
        cachedOffers = offers;

        renderStreams(streamsData, offerNames, offers);
    } catch (error) {
        streamsList.innerHTML = "";
        const errorEl = document.createElement("p");
        errorEl.className = "streams-list__empty";
        errorEl.textContent = `Ошибка запроса: ${error}`;
        streamsList.appendChild(errorEl);
    }
}

fetchKtBtn.addEventListener("click", async () => {
    fetchKtBtn.disabled = true;
    clearAllOffersState();
    setUnpushedChanges(false);
    await loadStreams();
    fetchKtBtn.disabled = false;
});

clearBtn.addEventListener("click", async () => {
    clearBtn.disabled = true;
    try {
        await clearAllPending();
        setUnpushedChanges(false);
        renderStreams(cachedStreams, cachedOfferNames, cachedOffers);
    } catch (error) {
        alert(`Не удалось пересчитать доли: ${error.message}`);
    } finally {
        clearBtn.disabled = false;
    }
});

pushKtBtn.addEventListener("click", async () => {
    pushKtBtn.disabled = true;
    try {
        await pushAllPending();
        clearAllOffersState();
        setUnpushedChanges(false);
        await loadStreams();
    } catch (error) {
        alert(`Не удалось отправить в Keitaro: ${error.message}`);
    } finally {
        pushKtBtn.disabled = false;
    }
});

loadStreams();
