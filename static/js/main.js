document.addEventListener("DOMContentLoaded", () => {
    // Autocierre suave de alertas de éxito tras 5 segundos
    document.querySelectorAll(".flash-container .alert-success").forEach((alertEl) => {
        window.setTimeout(() => {
            if (window.bootstrap && window.bootstrap.Alert) {
                const instance = window.bootstrap.Alert.getOrCreateInstance(alertEl);
                instance.close();
            }
        }, 5000);
    });
});
