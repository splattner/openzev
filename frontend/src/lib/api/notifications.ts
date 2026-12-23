import type {
    MeteringAlertEmail, MeteringAlertEmailRequest,
    Notification, NotificationList, NotificationListParams, NotificationsReadAll, NotificationUnreadCount,
} from '../../types/api'
import { api } from './client'

export async function fetchNotifications(params: NotificationListParams = {}): Promise<NotificationList> {
    const { data } = await api.get<NotificationList>('/notifications/', { params })
    return data
}

export async function fetchUnreadNotificationCount(): Promise<number> {
    const { data } = await api.get<NotificationUnreadCount>('/notifications/unread-count/')
    return data.count
}

export async function markNotificationRead(id: string): Promise<Notification> {
    const { data } = await api.post<Notification>(`/notifications/${id}/read/`)
    return data
}

export async function markAllNotificationsRead(zevId?: string): Promise<number> {
    const { data } = await api.post<NotificationsReadAll>('/notifications/read-all/', undefined, {
        params: zevId ? { zev: zevId } : undefined,
    })
    return data.updated
}

export async function fetchMeteringAlertEmail(zev: string): Promise<MeteringAlertEmail> {
    const { data } = await api.get<MeteringAlertEmail>(`/notifications/metering-email/${zev}/`)
    return data
}

export async function updateMeteringAlertEmail(zev: string, body: MeteringAlertEmailRequest): Promise<MeteringAlertEmail> {
    const { data } = await api.put<MeteringAlertEmail>(`/notifications/metering-email/${zev}/`, body)
    return data
}
