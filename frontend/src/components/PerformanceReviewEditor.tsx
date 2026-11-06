import { useEffect, useState } from "react";
import { send } from "../api";
import { Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function PerformanceReviewEditor({ visible }: { visible: boolean }) {
  const reviews = useQuery<{ items: Row[] }>(visible ? "/people/performance/reviews" : "");
  const ratings = useQuery<{ items: { value: number; label: string }[] }>(visible ? "/people/performance/rating-list" : "");
  const [selected, setSelected] = useState("");
  const [rating, setRating] = useState("");
  const [goals, setGoals] = useState("{}");
  const { act } = useAction();
  const review = reviews.data?.items?.find((row) => row.id === selected);
  useEffect(() => {
    if (review) {
      setRating(review.rating == null ? "" : String(review.rating));
      setGoals(JSON.stringify(review.goals || {}));
    }
  }, [review]);
  if (!visible) return null;
  return (
    <Panel title="Edit performance review" subtitle="Update goals and rating while the review is draft or submitted; acknowledged reviews remain locked.">
      {reviews.data?.items?.length ? (
        <form
          className="inline-actions"
          onSubmit={(event) => {
            event.preventDefault();
            act(async () => {
              let parsed: Record<string, unknown>;
              try {
                parsed = JSON.parse(goals);
              } catch {
                throw new Error("Goals must be valid JSON");
              }
              await send(
                `/people/performance/reviews/${selected}`,
                {
                  goals: parsed,
                  rating: rating === "" ? null : Number(rating),
                  status: review?.status || "DRAFT",
                },
                "PATCH",
              );
              reviews.reload();
            }, "Performance review updated");
          }}
        >
          <select required aria-label="Performance review" value={selected} onChange={(event) => setSelected(event.target.value)}>
            <option value="">Select review</option>
            {reviews.data.items.map((row) => (
              <option key={row.id} value={row.id}>
                {row.employee_number} · {row.status}
              </option>
            ))}
          </select>
          <select aria-label="Performance rating" value={rating} onChange={(event) => setRating(event.target.value)}>
            <option value="">No rating</option>
            {(ratings.data?.items || []).map((item) => (
              <option key={item.value} value={item.value}>
                {item.value} · {item.label}
              </option>
            ))}
          </select>
          <input aria-label="Performance goals" placeholder="Goals JSON" value={goals} onChange={(event) => setGoals(event.target.value)} />
          <Button type="submit" disabled={!review || review.status === "ACKNOWLEDGED"}>
            Save review
          </Button>
        </form>
      ) : (
        <Empty title="No performance reviews" text="Create a review before editing performance details." />
      )}
    </Panel>
  );
}
