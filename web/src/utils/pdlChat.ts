export interface CitationTextPart {
  text: string;
  ordinal?: number;
}

export function splitCitationText(content: string): CitationTextPart[] {
  const parts: CitationTextPart[] = [];
  const pattern = /\[(\d+)]/g;
  let offset = 0;
  for (const match of content.matchAll(pattern)) {
    const index = match.index ?? 0;
    if (index > offset) parts.push({ text: content.slice(offset, index) });
    parts.push({ text: match[0], ordinal: Number(match[1]) });
    offset = index + match[0].length;
  }
  if (offset < content.length) parts.push({ text: content.slice(offset) });
  return parts.length ? parts : [{ text: content }];
}

export function conversationTitle(question: string) {
  return question.trim().slice(0, 20) || "新会话";
}
