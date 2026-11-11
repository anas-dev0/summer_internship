/** The backend stores "untitled" until the first message generates a title. */
export function displayTitle(title: string): string {
  return !title || title === "untitled" ? "New chat" : title;
}
