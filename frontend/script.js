const API_URL = "http://127.0.0.1:8000/predict";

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

    const url = input.value.trim();
    if (!url) return;

    setLoading(true);
    hideResult();
    hideError();

    try {
        const data = await predict(url);
        showResult(data);
    } catch (err) {
        showError(err.message);
    } finally {
        setLoading(false);
    }
}

async function predict(url) {
    const response = await fetch(API_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url }),
    });

    if (!response.ok) {
        const detail = await response.text().catch(() => "");
        throw new Error(`Error ${response.status}: ${detail || "sin detalles"}`);
    }

    return response.json();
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