const CONFIG = {
    API_URL: window.PHISHING_API_URL || "http://127.0.0.1:8000/predict",
    NETWORK_ERROR_MSG: "No se pudo conectar con la API. Verifica que el backend esté corriendo.",
    GENERIC_ERROR_MSG: "Algo salió mal procesando tu solicitud.",
};

const FEATURE_LABELS = {
    URLLength: "Longitud de la URL",
    DomainLength: "Longitud del host",
    IsDomainIP: "Host es IP",
    NoOfSubDomain: "Subdominios",
    TLDLength: "Longitud del TLD",
    CharContinuationRate: "Tasa de caracteres consecutivos",
    HasObfuscation: "Tiene ofuscación",
    NoOfObfuscatedChar: "Caracteres ofuscados",
    ObfuscationRatio: "Ratio de ofuscación",
    NoOfLettersInURL: "Letras",
    LetterRatioInURL: "Ratio de letras",
    NoOfDegitsInURL: "Dígitos",
    DegitRatioInURL: "Ratio de dígitos",
    NoOfEqualsInURL: "Iguales (=)",
    NoOfQMarkInURL: "Interrogantes (?)",
    NoOfAmpersandInURL: "Ampersands (&)",
    NoOfOtherSpecialCharsInURL: "Otros especiales",
    SpacialCharRatioInURL: "Ratio de especiales",
    IsHTTPS: "Usa HTTPS",
};

const form = document.getElementById("predict-form");
const input = document.getElementById("url-input");
const submitBtn = document.getElementById("submit-btn");
const resultSection = document.getElementById("result");
const verdictBadge = document.getElementById("verdict-badge");
const confidenceText = document.getElementById("confidence-text");
const confidenceBar = document.getElementById("confidence-bar");
const urlDisplayed = document.getElementById("url-displayed");
const reasonText = document.getElementById("reason-text");
const featuresGrid = document.getElementById("features-grid");
const errorSection = document.getElementById("error");

form.addEventListener("submit", handleSubmit);

document.querySelectorAll(".chip").forEach((chip) => {
    chip.addEventListener("click", () => {
        input.value = chip.dataset.url;
        input.focus();
        form.requestSubmit();
    });
});

async function handleSubmit(event) {
    event.preventDefault();

    if (!input.checkValidity()) {
        input.reportValidity();
        return;
    }

    const url = input.value.trim();
    setLoading(true);
    hideResult();
    hideError();

    try {
        showResult(await predict(url));
    } catch (err) {
        handleError(err);
    } finally {
        setLoading(false);
    }
}

async function predict(url) {
    const response = await fetch(CONFIG.API_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url }),
    });

    if (!response.ok) {
        const error = new Error(`HTTP ${response.status}`);
        error.status = response.status;
        throw error;
    }

    return response.json();
}

function handleError(err) {
    console.error("[predict] error:", err);

    if (err instanceof TypeError) {
        showError(CONFIG.NETWORK_ERROR_MSG);
    } else if (err.status === 422) {
        showError("La URL no tiene un formato válido (debe empezar con http:// o https://).");
    } else if (err.status >= 500) {
        showError("El servidor tuvo un problema. Intenta de nuevo.");
    } else {
        showError(CONFIG.GENERIC_ERROR_MSG);
    }
}

function showResult(data) {
    const isPhishing = data.prediction === "phishing";
    const trusted = data.reason === "trusted_domain";

    resultSection.classList.remove("hidden", "phishing", "legitima");
    resultSection.classList.add(data.prediction);

    verdictBadge.textContent = trusted
        ? "Dominio conocido"
        : isPhishing
            ? "Phishing detectado"
            : "URL legítima";

    if (trusted) {
        confidenceText.textContent = "Tranco top 10k";
        confidenceBar.style.width = "100%";
    } else {
        confidenceText.textContent = `Confianza: ${(data.confidence * 100).toFixed(2)}%`;
        confidenceBar.style.width = `${Math.max(2, data.confidence * 100)}%`;
    }

    urlDisplayed.textContent = data.url;
    reasonText.textContent = trusted
        ? `El modelo dijo "${data.model_prediction}" (${(data.model_confidence * 100).toFixed(0)}%); la reputación del dominio prevaleció.`
        : `Decisión del modelo (${(data.model_confidence * 100).toFixed(2)}% de confianza).`;

    renderFeatures(data.features || {});
}

function renderFeatures(features) {
    featuresGrid.replaceChildren();
    for (const [key, value] of Object.entries(features)) {
        const row = document.createElement("div");
        row.className = "feature";

        const name = document.createElement("span");
        name.textContent = FEATURE_LABELS[key] || key;

        const val = document.createElement("strong");
        val.textContent = typeof value === "number"
            ? (Number.isInteger(value) ? value : value.toFixed(4))
            : String(value);

        row.append(name, val);
        featuresGrid.appendChild(row);
    }
}

function showError(message) {
    errorSection.textContent = message;
    errorSection.classList.remove("hidden");
}

function hideResult() {
    resultSection.classList.add("hidden");
}

function hideError() {
    errorSection.classList.add("hidden");
}

function setLoading(isLoading) {
    submitBtn.disabled = isLoading;
    submitBtn.textContent = isLoading ? "Analizando..." : "Analizar";
    input.setAttribute("aria-busy", String(isLoading));
}

// Permite compartir demos: ?url=https%3A%2F%2Fgithub.com%2Ftorvalds
const sharedUrl = new URLSearchParams(window.location.search).get("url");
if (sharedUrl) {
    input.value = sharedUrl;
    form.requestSubmit();
}
