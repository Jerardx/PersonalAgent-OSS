import { notifications } from '@mantine/notifications'

/** Run an API call, toast on success/failure, swallow the error. */
export async function withNotify<T>(fn: () => Promise<T>, success?: string): Promise<T | undefined> {
  try {
    const r = await fn()
    if (success) notifications.show({ message: success, color: 'teal', autoClose: 2000 })
    return r
  } catch (e) {
    notifications.show({ title: 'Error', message: (e as Error).message, color: 'red', autoClose: 5000 })
    return undefined
  }
}
