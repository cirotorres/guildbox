import fallbackAvatar from "../../assets/icons/icon-f-1.png";
import iconF1 from "../../assets/icons/icon-f-1.png";
import iconF2 from "../../assets/icons/icon-f-2.png";
import iconF3 from "../../assets/icons/icon-f-3.png";
import iconM1 from "../../assets/icons/icon-m-1.png";
import iconM2 from "../../assets/icons/icon-m-2.png";
import iconM3 from "../../assets/icons/icon-m-3.png";

export interface AgentAvatarOption {
  id: string;
  label: string;
  src: string;
}

export const agentAvatarOptions: AgentAvatarOption[] = [
  { id: "icon-f-1", label: "Avatar feminino 1", src: iconF1 },
  { id: "icon-f-2", label: "Avatar feminino 2", src: iconF2 },
  { id: "icon-f-3", label: "Avatar feminino 3", src: iconF3 },
  { id: "icon-m-1", label: "Avatar masculino 1", src: iconM1 },
  { id: "icon-m-2", label: "Avatar masculino 2", src: iconM2 },
  { id: "icon-m-3", label: "Avatar masculino 3", src: iconM3 },
];

export function getAgentAvatarSrc(avatarId?: string | null) {
  return (
    agentAvatarOptions.find((avatar) => avatar.id === avatarId)?.src ?? fallbackAvatar
  );
}

export function AgentAvatar({
  avatarId,
  name,
  className = "",
}: {
  avatarId?: string | null;
  name?: string;
  className?: string;
}) {
  return (
    <span className={`agent-avatar agent-avatar--image ${className}`.trim()}>
      <img src={getAgentAvatarSrc(avatarId)} alt={name ? `Avatar de ${name}` : "Avatar"} />
    </span>
  );
}
