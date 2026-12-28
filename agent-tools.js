/* Public, read-only WebMCP tool. No licence requests or downloads are performed. */
(function () {
  "use strict";
  if (!navigator.modelContext || typeof navigator.modelContext.registerTool !== "function") return;
  try {
    var registration = navigator.modelContext.registerTool({
      name: "get_backup_scheduler_editions",
      description: "Read the public Backup Scheduler editions, listed INR prices, supported workloads and storage targets. Does not submit requests, activate licences or download files.",
      inputSchema: { type: "object", properties: {}, additionalProperties: false },
      annotations: { readOnlyHint: true },
      execute: async function () {
        var response = await fetch("agent-data.json");
        if (!response.ok) throw new Error("Public product information is temporarily unavailable.");
        var data = await response.json();
        return { content: [{ type: "text", text: JSON.stringify(data) }] };
      }
    });
    if (registration && typeof registration.catch === "function") registration.catch(function () {});
  } catch (error) {
    // Unsupported experimental APIs must not affect the existing website.
  }
})();
