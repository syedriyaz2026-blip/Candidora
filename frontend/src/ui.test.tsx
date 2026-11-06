import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { Badge, Button, Field, Score, Toggle } from "./ui";
import { dateTimeLocalToIso, list, money } from "./api";

describe("workspace controls", () => {
  it("disables repeat actions while a request is pending", () => {
    const click = vi.fn();
    render(
      <Button busy onClick={click}>
        Save role
      </Button>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Save role" }));
    expect(click).not.toHaveBeenCalled();
  });
  it("keeps action buttons from submitting surrounding forms by default", () => {
    render(<Button>Open editor</Button>);
    expect(screen.getByRole("button", { name: "Open editor" })).toHaveAttribute(
      "type",
      "button",
    );
  });
  it("exposes toggle state and label for keyboard and screen reader users", () => {
    const change = vi.fn();
    render(
      <Toggle checked={true} onChange={change} label="Enable this role" />,
    );
    const toggle = screen.getByRole("switch", { name: "Enable this role" });
    expect(toggle).toHaveAttribute("aria-checked", "true");
    fireEvent.click(toggle);
    expect(change).toHaveBeenCalledWith(false);
  });
  it("announces pending button actions", () => {
    render(<Button busy>Saving changes</Button>);
    expect(screen.getByRole("button", { name: "Saving changes" })).toHaveAttribute("aria-busy", "true");
  });
  it("renders unknown matching scores without inventing a percentage", () => {
    render(<Score value={null} />);
    expect(
      screen.getByTitle("System-generated matching estimate"),
    ).toHaveTextContent("—");
  });
  it("associates form labels and presents manual review honestly", () => {
    render(
      <>
        <Field label="Role name">
          <input />
        </Field>
        <Badge>MANUAL_REVIEW</Badge>
      </>,
    );
    expect(screen.getByLabelText("Role name")).toBeInTheDocument();
    expect(screen.getByText("manual review")).toBeInTheDocument();
  });
  it("normalizes lists and leaves unknown salary undisclosed", () => {
    expect(list(" Python, FastAPI, , SQL ")).toEqual([
      "Python",
      "FastAPI",
      "SQL",
    ]);
    expect(money(null)).toBe("Not disclosed");
  });
  it("serializes local date-time controls as explicit instants", () => {
    expect(dateTimeLocalToIso("2030-06-01T09:30")).toMatch(/Z$/);
    expect(dateTimeLocalToIso("")).toBeNull();
  });
});
