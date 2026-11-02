import { send } from "../api";
import { Button, Empty, Panel, useAction, useQuery } from "../ui";

type Letter = { letter_type: string; released_at?: string; note?: string; signed_at?: string };

export function ConfirmationLetterSelfServicePanel({ visible }: { visible: boolean }) {
  const letters = useQuery<{ items: Letter[] }>(visible ? "/people/self-service/confirmation/letters" : "");
  const { act, busy } = useAction();
  if (!visible) return null;
  const items = letters.data?.items || [];
  return <Panel title="Confirmation letters" subtitle="Review and acknowledge confirmation letters released by HR.">
    {!items.length ? <Empty title="No confirmation letters" text="Released letters will appear here." /> : <div className="stack-list">
      {items.map((letter) => <div className="list-row" key={letter.letter_type}>
        <div><strong>{letter.letter_type.replaceAll("_", " ")}</strong><small>Released {letter.released_at ? new Date(letter.released_at).toLocaleString() : ""}</small>{letter.note && <small>{letter.note}</small>}</div>
        {letter.signed_at ? <span className="badge success">Acknowledged</span> : <Button busy={busy} onClick={() => act(async () => { await send(`/people/self-service/confirmation/letters/${letter.letter_type}/sign`, {}); letters.reload(); }, "Letter acknowledged")}>Acknowledge</Button>}
      </div>)}
    </div>}
  </Panel>;
}
