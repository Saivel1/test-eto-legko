const streamsList = document.getElementById("streams-list");
const fetchKtBtn = document.getElementById("fetch-kt-btn");
const clearBtn = document.getElementById("clear-btn");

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

function defaultOffersState(stream, offerNames) {
    return stream.offers.map((offer) => ({
        offerId: offer.offer_id,
        offerName: offerNames.get(offer.offer_id) ?? `Оффер #${offer.offer_id}`,
        share: offer.share,
        pinned: false,
        pending: false,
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
    state.push({ offerId, offerName, share: 0, pinned: false, pending: true });
    await recalculate(stream, state);
}

async function removeOfferAndRecalculate(stream, index) {
    const state = getOffersState(stream.id);
    if (!state || !state[index] || !state[index].pending) {
        return;
    }
    state.splice(index, 1);

    if (state.length === 0) {
        setOffersState(stream.id, state);
        return;
    }

    await recalculate(stream, state);
}

async function clearPendingAndRecalculate(stream) {
    const state = getOffersState(stream.id);
    if (!state) {
        return;
    }
    const filtered = state.filter((o) => !o.pending);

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

function buildOfferOptions(select, offers) {
    select.innerHTML = "";

    if (offers.length === 0) {
        const option = document.createElement("option");
        option.value = "";
        option.disabled = true;
        option.selected = true;
        option.textContent = "Нет доступных офферов";
        select.appendChild(option);
        return;
    }

    for (const offer of offers) {
        const option = document.createElement("option");
        option.value = offer.id;
        option.textContent = offer.name;
        select.appendChild(option);
    }
}

function buildAddOffer(offers, offerNames, targetStream) {
    const wrapper = document.createElement("div");
    wrapper.className = "add-offer";

    const select = document.createElement("select");
    select.className = "add-offer__select";
    buildOfferOptions(select, offers);

    const button = document.createElement("button");
    button.type = "button";
    button.className = "add-offer__button";
    button.textContent = "Добавить";
    button.disabled = !targetStream;
    button.addEventListener("click", async () => {
        if (!targetStream) {
            return;
        }
        const option = select.selectedOptions[0];
        if (!option || !option.value) {
            return;
        }

        button.disabled = true;
        try {
            await addOfferAndRecalculate(targetStream, offerNames, Number(option.value), option.textContent);
            renderStreams(cachedStreams, cachedOfferNames, cachedOffers);
        } catch (error) {
            alert(`Не удалось пересчитать доли: ${error.message}`);
            button.disabled = false;
        }
    });

    wrapper.appendChild(select);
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
        removeBtn.textContent = "Удалить";
        removeBtn.disabled = !entry.pending;
        if (entry.pending) {
            removeBtn.setAttribute("aria-label", `Удалить ${entry.offerName}`);
            removeBtn.addEventListener("click", async () => {
                removeBtn.disabled = true;
                try {
                    await removeOfferAndRecalculate(stream, index);
                    renderStreams(cachedStreams, cachedOfferNames, cachedOffers);
                } catch (error) {
                    alert(`Не удалось пересчитать доли: ${error.message}`);
                    removeBtn.disabled = false;
                }
            });
        } else {
            removeBtn.title = "Пока недоступно";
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
    await loadStreams();
    fetchKtBtn.disabled = false;
});

clearBtn.addEventListener("click", async () => {
    clearBtn.disabled = true;
    try {
        await clearAllPending();
        renderStreams(cachedStreams, cachedOfferNames, cachedOffers);
    } catch (error) {
        alert(`Не удалось пересчитать доли: ${error.message}`);
    } finally {
        clearBtn.disabled = false;
    }
});

loadStreams();
