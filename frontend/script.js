const CONFIG = {
    API_URL: "http://127.0.0.1:8000/predict",
    NETWORK_ERROR_MSG: "No se pudo conectar con el servidor. Verifica que la API esté corriendo.",
    GENERIC_ERROR_MSG: "Algo salió mal procesando tu solicitud.",
};

const form = document.getElementById("predict-form");
const input = document.getElementById("url-input");
const submitBtn = document.getElementById("submit-btn");
const resultSection = document.getElementById("result");
const verdictBadge = document.getElementById("verdict-badge");
const confidenceText = document.getElementById("confidence-text");
const urlDisplayed = document.getElementById("url-displayed");
const errorSection = document.getElementById("error");

form.addEventListener("submit", handleSubmit);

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
        const data = await predict(url);
        showResult(data);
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
        const detail = await response.text().catch(() => "");
        const error = new Error(`HTTP ${response.status}`);
        error.status = response.status;
        error.detail = detail;
        throw error;
    }

    return response.json();
}

function handleError(err) {
    console.error("[predict] error:", err);

    if (err instanceof TypeError) {
        showError(CONFIG.NETWORK_ERROR_MSG);
        return;
    }

    if (err.status === 422) {
        showError("La URL no tiene un formato válido.");
        return;
    }

    if (err.status >= 500) {
        showError("El servidor tuvo un problema. Intenta de nuevo.");
        return;
    }

    showError(CONFIG.GENERIC_ERROR_MSG);
}

function showResult(data) {
    resultSection.classList.remove("hidden", "phishing", "legitima");
    resultSection.classList.add(data.prediction);

    verdictBadge.textContent = data.prediction === "phishing"
        ? "Phishing detectado"
        : "URL legítima";

    const pct = (data.confidence * 100).toFixed(2);
    confidenceText.textContent = `Confianza: ${pct}%`;
    urlDisplayed.textContent = data.url;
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
}