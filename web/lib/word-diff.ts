import { diffArrays } from "diff";

export interface DiffPart {
  value: string;
  added?: boolean;
  removed?: boolean;
}

/**
 * 한국어용 단어 diff.
 *
 * jsdiff 의 diffWords 는 한글을 '단어 문자'로 보지 않아 음절 단위로 쪼갠다("장성급" → 장·성·급).
 * 공백과 문장부호로만 끊어 어절 단위로 비교한다. 조사가 붙은 어절이 통째로 칠해지는 편이 읽기 쉽다.
 */
const TOKEN = /(\s+|[,.;:·ㆍ()「」『』<>\[\]"“”'‘’])/;

export function wordDiff(before: string, after: string): DiffPart[] {
  const a = before.split(TOKEN).filter(Boolean);
  const b = after.split(TOKEN).filter(Boolean);
  return diffArrays(a, b).map((part) => ({
    value: part.value.join(""),
    added: part.added,
    removed: part.removed,
  }));
}
