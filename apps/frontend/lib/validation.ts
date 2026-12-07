export interface FormErrors { [field: string]: string }

export function validateSetupForm(username: string, password: string, confirmPassword: string): FormErrors {
  const e: FormErrors = {};
  if (username.length < 3 || username.length > 50) e.username = "아이디는 3~50자여야 합니다.";
  if (password.length < 8) e.password = "비밀번호는 8자 이상이어야 합니다.";
  if (password !== confirmPassword) e.confirmPassword = "비밀번호 확인이 일치하지 않습니다.";
  return e;
}

export function validateLoginForm(username: string, password: string): FormErrors {
  const e: FormErrors = {};
  if (!username.trim()) e.username = "아이디를 입력하세요.";
  if (!password) e.password = "비밀번호를 입력하세요.";
  return e;
}

export function validatePasswordChange(current: string, next: string, confirm: string): FormErrors {
  const e: FormErrors = {};
  if (!current) e.current = "현재 비밀번호를 입력하세요.";
  if (next.length < 8) e.next = "새 비밀번호는 8자 이상이어야 합니다.";
  if (next !== confirm) e.confirm = "새 비밀번호 확인이 일치하지 않습니다.";
  return e;
}
