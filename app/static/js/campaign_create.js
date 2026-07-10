const offerSelect = document.getElementById("offer");
const geoList = document.getElementById("geo-list");
const geoSearch = document.getElementById("geo-search");
const geoPins = document.getElementById("geo-pins");
const geoPinsList = document.getElementById("geo-pins-list");
const geoPinsClear = document.getElementById("geo-pins-clear");
const form = document.getElementById("campaign-form");
const payloadPreview = document.getElementById("payload-preview");
const campaignList = document.getElementById("campaign-list");

let geos = {};
const selectedGeos = new Set();

function renderOffers(offers) {
    offerSelect.innerHTML = "";
    for (const offer of offers) {
        const option = document.createElement("option");
        option.value = offer.id;
        option.textContent = offer.name;
        offerSelect.appendChild(option);
    }
}

function toggleGeo(code, checked) {
    if (checked) {
        selectedGeos.add(code);
    } else {
        selectedGeos.delete(code);
    }
    renderPins();
}

function renderGeos(entries) {
    geoList.innerHTML = "";

    if (entries.length === 0) {
        const empty = document.createElement("p");
        empty.className = "geo-list__empty";
        empty.textContent = "Ничего не найдено";
        geoList.appendChild(empty);
        return;
    }

    for (const [code, name] of entries) {
        const label = document.createElement("label");

        const checkbox = document.createElement("input");
        checkbox.type = "checkbox";
        checkbox.name = "geo";
        checkbox.value = code;
        checkbox.checked = selectedGeos.has(code);
        checkbox.addEventListener("change", () => toggleGeo(code, checkbox.checked));

        label.appendChild(checkbox);
        label.appendChild(document.createTextNode(`${name} (${code})`));
        geoList.appendChild(label);
    }
}

function renderPins() {
    geoPinsList.innerHTML = "";
    geoPins.hidden = selectedGeos.size === 0;

    for (const code of selectedGeos) {
        const pin = document.createElement("span");
        pin.className = "geo-pin";
        pin.textContent = geos[code] || code;

        const remove = document.createElement("button");
        remove.type = "button";
        remove.className = "geo-pin__remove";
        remove.textContent = "×";
        remove.setAttribute("aria-label", `Убрать ${geos[code] || code}`);
        remove.addEventListener("click", () => {
            selectedGeos.delete(code);
            renderPins();
            renderGeos(filterGeos(geoSearch.value));
        });

        pin.appendChild(remove);
        geoPinsList.appendChild(pin);
    }
}

function filterGeos(query) {
    const entries = Object.entries(geos);
    if (!query) {
        return entries;
    }
    const lowerQuery = query.toLowerCase();
    return entries.filter(([code, name]) =>
        name.toLowerCase().includes(lowerQuery) || code.toLowerCase().includes(lowerQuery)
    );
}

async function loadDefaults() {
    const response = await fetch("/api/v1/campaigns/defaults");
    const data = await response.json();

    renderOffers(data.offers);

    geos = data.geos;
    renderGeos(Object.entries(geos));
}

function renderCampaigns(campaigns) {
    campaignList.innerHTML = "";

    if (campaigns.length === 0) {
        const empty = document.createElement("p");
        empty.className = "campaign-list__empty";
        empty.textContent = "Кампаний пока нет";
        campaignList.appendChild(empty);
        return;
    }

    for (const campaign of campaigns) {
        const item = document.createElement("a");
        item.className = "campaign-list__item";
        item.href = `/campaigns/${campaign.campaign_id}/streams`;
        item.textContent = campaign.name;
        campaignList.appendChild(item);
    }
}

async function loadCampaigns() {
    try {
        const response = await fetch("/api/v1/campaigns");
        const data = await response.json();

        if (!response.ok) {
            campaignList.innerHTML = "";
            const error = document.createElement("p");
            error.className = "campaign-list__empty";
            error.textContent = `Ошибка: ${JSON.stringify(data.detail ?? data)}`;
            campaignList.appendChild(error);
            return;
        }

        renderCampaigns(data);
    } catch (error) {
        campaignList.innerHTML = "";
        const errorEl = document.createElement("p");
        errorEl.className = "campaign-list__empty";
        errorEl.textContent = `Ошибка запроса: ${error}`;
        campaignList.appendChild(errorEl);
    }
}

geoSearch.addEventListener("input", (event) => {
    renderGeos(filterGeos(event.target.value));
});

geoPinsClear.addEventListener("click", () => {
    selectedGeos.clear();
    renderPins();
    renderGeos(filterGeos(geoSearch.value));
});

form.addEventListener("submit", async (event) => {
    event.preventDefault();

    const payload = {
        name: document.getElementById("name").value,
        offer_id: Number(offerSelect.value),
        geo: Array.from(selectedGeos),
    };

    const submitButton = form.querySelector("button[type='submit']");
    submitButton.disabled = true;

    payloadPreview.hidden = false;

    try {
        const response = await fetch("/api/v1/campaigns", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
        });

        const data = await response.json();

        if (!response.ok) {
            payloadPreview.textContent = `Ошибка: ${JSON.stringify(data.detail ?? data, null, 2)}`;
            return;
        }

        payloadPreview.textContent = `Кампания создана, id: ${data}. Переход к стримам...`;
        window.location.href = `/campaigns/${data}/streams`;
    } catch (error) {
        payloadPreview.textContent = `Ошибка запроса: ${error}`;
    } finally {
        submitButton.disabled = false;
    }
});

loadDefaults();
loadCampaigns();
