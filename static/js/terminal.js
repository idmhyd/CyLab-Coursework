"use strict";

const terminalForm = document.querySelector("[data-terminal-form]");
if (terminalForm) {
    const commandInput = terminalForm.querySelector("[name=command]");
    const terminalOutput = document.querySelector("[data-terminal-output]");
    const currentDirectory = document.querySelector("[data-terminal-cwd]");
    const runButton = terminalForm.querySelector("button");
    const commandStatus = document.querySelector("[data-terminal-status]");
    const errorMessage = document.querySelector("[data-terminal-error]");
    const commandHistory = Array.from(
        terminalOutput.querySelectorAll("[data-command]"),
        entry => entry.dataset.command
    );
    let historyPosition = commandHistory.length;
    let draftCommand = "";
    let requestPending = false;
    commandInput.addEventListener("keydown", event => {
        if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
        if (event.key !== "ArrowUp" && event.key !== "ArrowDown") return;
        event.preventDefault();
        // Keep the unsent text so ArrowDown can return to it after browsing history.
        if (historyPosition === commandHistory.length) draftCommand = commandInput.value;
        if (event.key === "ArrowUp") {
            historyPosition = Math.max(0, historyPosition - 1);
        } else {
            historyPosition = Math.min(commandHistory.length, historyPosition + 1);
        }
        commandInput.value = historyPosition === commandHistory.length
            ? draftCommand
            : commandHistory[historyPosition];
    });
    terminalForm.addEventListener("submit", async event => {
        event.preventDefault();
        if (!terminalForm.reportValidity() || requestPending) return;
        const command = commandInput.value;
        const formData = new FormData(terminalForm);
        requestPending = true;
        runButton.setAttribute("aria-disabled", "true");
        terminalForm.setAttribute("aria-busy", "true");
        commandStatus.textContent = "Running virtual command…";
        errorMessage.hidden = true;
        errorMessage.textContent = "";
        let failureMessage = "Connection unavailable. Try again.";
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), 10000);
        try {
            const response = await fetch(terminalForm.action, {
                method: "POST", body: formData, headers: {"Accept": "application/json"},
                credentials: "same-origin", signal: controller.signal
            });
            const responseType = response.headers.get("Content-Type");
            if (!responseType?.includes("application/json")) {
                failureMessage = "Session or security check failed. Reload the page and log in if needed.";
                throw new Error();
            }
            failureMessage = "The command response could not be read. Try again.";
            const commandResult = await response.json();
            if (!response.ok) {
                failureMessage = commandResult.error || "Command unavailable. Try again.";
                throw new Error();
            }
            const entry = document.createElement("div");
            entry.className = "terminal-entry";
            entry.dataset.command = command;
            const prompt = document.createElement("p");
            prompt.textContent = "$ " + command;
            const outputText = document.createElement("pre");
            // Treat command output as text, even when a virtual file contains markup.
            outputText.textContent = commandResult.output;
            entry.append(prompt, outputText);
            terminalOutput.append(entry);
            while (terminalOutput.querySelectorAll(".terminal-entry").length > 30) {
                terminalOutput.querySelector(".terminal-entry").remove();
            }
            terminalOutput.scrollTop = terminalOutput.scrollHeight;
            currentDirectory.textContent = commandResult.cwd;
            commandHistory.push(command);
            if (commandHistory.length > 30) commandHistory.shift();
            historyPosition = commandHistory.length;
            draftCommand = "";
            if (commandInput.value === command) commandInput.value = "";
            commandStatus.textContent = "Command complete.";
        } catch (error) {
            errorMessage.textContent = error.name === "AbortError"
                ? "The command timed out. Try again." : failureMessage;
            errorMessage.hidden = false;
            commandStatus.textContent = "Command failed.";
        } finally {
            clearTimeout(timeout);
            requestPending = false;
            runButton.removeAttribute("aria-disabled");
            terminalForm.removeAttribute("aria-busy");
        }
    });
}
