import { useTranslation } from 'react-i18next'
import { AppTabs } from '../components/AppTabs'
import { usePageNavigation } from '../lib/usePageNavigation'
import { AdminPdfTemplatesPage } from './AdminPdfTemplatesPage'
import { AdminEmailTemplatesPage } from './AdminEmailTemplatesPage'
import { EMAIL_TEMPLATE_KEYS } from '../lib/emailTemplateFields'
import { PDF_TEMPLATE_TABS, selectedTemplate, type AdminTemplatesTab } from '../lib/adminTemplateTabs'
import { PageHeader } from '../components/PageHeader'

/** The route selects PDF or email. The template query parameter selects the document. */
export function AdminTemplatesHubPage({ tab = 'pdf' }: { tab?: AdminTemplatesTab }) {
    const { t } = useTranslation()
    const { searchParams, updateParams } = usePageNavigation()
    const selected = selectedTemplate(tab, searchParams)

    function handleTabChange(value: string | null) {
        if (!value || value === selected) return
        const category = PDF_TEMPLATE_TABS.some((key) => key === value) ? 'pdf' : 'email'
        updateParams(params => params.set('template', value), { pathname: `/admin/templates/${category}` })
    }

    return (
        <div className="page-stack">
            <PageHeader eyebrow={t('nav.platformScope')} title={t('pages.adminTemplates.title')} />

            <AppTabs
                value={selected}
                keepMounted={false}
                onChange={handleTabChange}
            >
                <div className="template-tabs-rows">
                    <div className="template-tabs-row">
                        <span className="template-tab-group" id="template-tabs-group-pdf">
                            {t('pages.adminTemplates.tabs.pdf')}
                        </span>
                        <AppTabs.List aria-labelledby="template-tabs-group-pdf">
                            {PDF_TEMPLATE_TABS.map((key) => (
                                <AppTabs.Tab key={key} value={key}>
                                    {t(`pages.adminTemplates.items.${key}`)}
                                </AppTabs.Tab>
                            ))}
                        </AppTabs.List>
                    </div>
                    <div className="template-tabs-row">
                        <span className="template-tab-group" id="template-tabs-group-email">
                            {t('pages.adminTemplates.tabs.email')}
                        </span>
                        <AppTabs.List aria-labelledby="template-tabs-group-email">
                            {EMAIL_TEMPLATE_KEYS.map((key) => (
                                <AppTabs.Tab key={key} value={key}>
                                    {t(`pages.adminTemplates.items.${key}`)}
                                </AppTabs.Tab>
                            ))}
                        </AppTabs.List>
                    </div>
                </div>

                {PDF_TEMPLATE_TABS.map((key) => (
                    <AppTabs.Panel key={key} value={key}>
                        <AdminPdfTemplatesPage template={key} />
                    </AppTabs.Panel>
                ))}
                {EMAIL_TEMPLATE_KEYS.map((key) => (
                    <AppTabs.Panel key={key} value={key}>
                        <AdminEmailTemplatesPage template={key} />
                    </AppTabs.Panel>
                ))}
            </AppTabs>
        </div>
    )
}
