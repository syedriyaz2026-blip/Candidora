import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";
import { fileToBase64 } from "../hr/api";

export function StatutoryConfigurationPanel({ visible }: { visible: boolean }) {
  const configurations = useQuery<{ items: Row[] }>(visible ? "/statutory/configurations" : "");
  const [form, setForm] = useState({
    config_type: "LAW",
    code: "",
    name: "",
    state: "ALL",
    settings: "{}",
  });
  const [template, setTemplate] = useState({
    code: "",
    name: "",
    file_name: "",
    content_base64: "",
  });
  const { act } = useAction();
  if (!visible) return null;
  return (
    <Panel title="Statutory configuration" subtitle="Maintain organization-scoped establishment, law, act, form, hierarchy, upload-template, register, report, location, and holiday settings.">
      <form
        className="inline-actions"
        onSubmit={(event) => {
          event.preventDefault();
          act(async () => {
            let settings: Record<string, unknown>;
            try {
              settings = JSON.parse(form.settings);
            } catch {
              throw new Error("Settings must be valid JSON");
            }
            await send("/statutory/configurations", { ...form, settings }, "PUT");
            setForm({
              config_type: "LAW",
              code: "",
              name: "",
              state: "ALL",
              settings: "{}",
            });
            configurations.reload();
          }, "Statutory configuration saved");
        }}
      >
        <select aria-label="Statutory configuration type" value={form.config_type} onChange={(event) => setForm({ ...form, config_type: event.target.value })}>
          <option value="ESTABLISHMENT">Establishment</option>
          <option value="LAW">Law</option>
          <option value="ACT">Act</option>
          <option value="FORM">Form</option>
          <option value="HIERARCHY">Hierarchy</option>
          <option value="UPLOAD_TEMPLATE">Upload template</option>
          <option value="REGISTER">Register</option>
          <option value="REPORT">Report</option>
          <option value="LOCATION">Location</option>
          <option value="HOLIDAY">Holiday</option>
        </select>
        <input required aria-label="Statutory configuration code" placeholder="Code" value={form.code} onChange={(event) => setForm({ ...form, code: event.target.value })} />
        <input required aria-label="Statutory configuration name" placeholder="Name" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} />
        <input aria-label="Statutory configuration state" placeholder="State / ALL" value={form.state} onChange={(event) => setForm({ ...form, state: event.target.value })} />
        <input aria-label="Statutory configuration settings" placeholder="Settings JSON" value={form.settings} onChange={(event) => setForm({ ...form, settings: event.target.value })} />
        <Button type="submit">Save configuration</Button>
      </form>
      <form
        className="inline-actions"
        onSubmit={(event) => {
          event.preventDefault();
          act(async () => {
            await send(
              "/statutory/upload-templates",
              {
                ...template,
                content_base64: await fileToBase64(new Blob([template.content_base64], { type: "text/csv" })),
                content_type: "text/csv",
              },
              "PUT",
            );
            setTemplate({
              code: "",
              name: "",
              file_name: "",
              content_base64: "",
            });
          }, "Upload template saved");
        }}
      >
        <input required aria-label="Template code" placeholder="Template code" value={template.code} onChange={(e) => setTemplate({ ...template, code: e.target.value })} />
        <input required aria-label="Template name" placeholder="Template name" value={template.name} onChange={(e) => setTemplate({ ...template, name: e.target.value })} />
        <input required aria-label="Template file name" placeholder="File name" value={template.file_name} onChange={(e) => setTemplate({ ...template, file_name: e.target.value })} />
        <textarea required aria-label="Template content" placeholder="CSV template content" value={template.content_base64} onChange={(e) => setTemplate({ ...template, content_base64: e.target.value })} />
        <Button type="submit">Save upload template</Button>
      </form>
      {configurations.data?.items?.length ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Type</th>
                <th>Code</th>
                <th>Name</th>
                <th>State</th>
                <th>Status</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {configurations.data.items.map((row) => (
                <tr key={row.id}>
                  <td>{row.config_type}</td>
                  <td>{row.code}</td>
                  <td>{row.name}</td>
                  <td>{row.state}</td>
                  <td>
                    <Badge>{row.active ? "ACTIVE" : "INACTIVE"}</Badge>
                  </td>
                  <td>
                    {row.active && (
                      <Button
                        variant="ghost"
                        onClick={() =>
                          act(async () => {
                            await send("/statutory/configurations/bulk-archive", { ids: [row.id] });
                            configurations.reload();
                          }, "Configuration archived")
                        }
                      >
                        Archive
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty title="No statutory configurations" text="Add a law, act, form, establishment, location, or holiday configuration." />
      )}
    </Panel>
  );
}
