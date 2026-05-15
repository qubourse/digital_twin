import { TAB_LABELS, TABS, type SourceTab } from "../../knowledge/constants";

export default function SourceTabs({
  tab,
  onChange,
}: {
  tab: SourceTab;
  onChange: (t: SourceTab) => void;
}) {
  return (
    <div className="tabs" role="tablist">
      {TABS.map((t) => (
        <button
          key={t}
          type="button"
          className={tab === t ? "tab active" : "tab"}
          onClick={() => onChange(t)}
        >
          {TAB_LABELS[t]}
        </button>
      ))}
    </div>
  );
}
