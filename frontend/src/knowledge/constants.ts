import type { KnowledgeSourceType } from "../api";

export type SourceTab = KnowledgeSourceType;

export const TAB_LABELS: Record<SourceTab, string> = {
  text: "Texte",
  conversation: "Conversation",
  file: "Fichier",
  image: "Image",
  url: "Site web",
};

export const TABS: SourceTab[] = ["text", "conversation", "file", "image", "url"];
