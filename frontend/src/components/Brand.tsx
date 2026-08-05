import guildboxIcon from "../assets/icons/icon-guildbox.png";

export function Brand({ compact = false }: { compact?: boolean }) {
  return (
    <div className={`brand${compact ? " brand--compact" : ""}`} aria-label="GuildBox">
      <span className="brand__mark-frame" aria-hidden="true">
        <img className="brand__mark" src={guildboxIcon} alt="" />
      </span>
      {!compact && (
        <span className="brand__name">
          Guild<span>Box</span>
        </span>
      )}
    </div>
  );
}
