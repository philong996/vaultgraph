import { useNavigate } from "react-router";
import { NoteSearchBox } from "./NoteSearchBox";

// The header's "go to note" box: type part of a title, arrow keys to choose, Enter to open.
export function GoToNote() {
  const navigate = useNavigate();
  return (
    <NoteSearchBox label="Go to note" onPick={(n) => navigate(`/note?path=${encodeURIComponent(n.path)}`)} />
  );
}
