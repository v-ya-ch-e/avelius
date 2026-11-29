import { z } from "zod";
import { StudioError, StudioTransport } from "./http";

const accountSchema = z.object({
  id: z.guid(),
  subject: z.string().min(1).max(160),
  role: z.literal("educator"),
  display_name: z.string().min(1).max(160),
  email: z.string().min(1).max(320),
});
const accountSessionSchema = z.object({ account: accountSchema });
const studioAuthUrl = "/v2/auth/studio";

export type StudioAccount = z.infer<typeof accountSchema>;
export type StudioLogin = { email: string; password: string };
export type StudioRegistration = StudioLogin & { display_name: string };

export function createStudioAuthentication() {
  const transport = new StudioTransport();

  async function authenticate(action: "login" | "register", input: StudioLogin | StudioRegistration, signal?: AbortSignal) {
    try {
      const { account } = await transport.json(`${studioAuthUrl}/${action}`, accountSessionSchema, signal, "POST", input);
      return account;
    } catch (error) {
      if (error instanceof StudioError) {
        const message = error.status === 401 && action === "login" ? "Check your email and password."
          : error.code === "email_unavailable" ? "This email is unavailable." : error.message;
        throw new StudioError(error.status, error.code, error.fields, error.currentRevision, error.retryAt, message);
      }
      throw error;
    }
  }

  return {
    login: (input: StudioLogin, signal?: AbortSignal) => authenticate("login", input, signal),
    register: (input: StudioRegistration, signal?: AbortSignal) => authenticate("register", input, signal),
    async session(signal?: AbortSignal) {
      const { account } = await transport.json(`${studioAuthUrl}/session`, accountSessionSchema, signal);
      return account;
    },
    logout: (signal?: AbortSignal) => transport.empty(`${studioAuthUrl}/logout`, signal),
    close: () => transport.close(),
  };
}
