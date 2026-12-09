export interface AuthUser {
  id: string
  email: string
}

export interface LoginResult {
  access_token: string
  token_type: string
  expires_at: string
  user: AuthUser
}
