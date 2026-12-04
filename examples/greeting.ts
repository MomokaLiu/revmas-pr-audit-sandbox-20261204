export function greeting(template: string, name: string): string {
  return template.replace("{name}", () => name);
}
