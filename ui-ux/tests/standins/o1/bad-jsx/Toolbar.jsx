import { Search, X } from "lucide-react";

export function Toolbar() {
  return (
    <div className="toolbar">
      <Search size={24} strokeWidth={2} />
      <X size={24} strokeWidth={1.25} />
    </div>
  );
}
