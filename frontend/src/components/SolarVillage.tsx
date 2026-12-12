/** Decorative Alpine landscape. Repeated buildings share the same solar roof. */
export function SolarVillage() {
    return (
        <svg className="solar-village" viewBox="0 0 480 252" aria-hidden="true">
            <defs>
                <g id="village-house">
                    <path fill="var(--brand-light)" d="M0 30 26 2l26 28v39H0Z" />
                    <path fill="var(--brand-accent)" d="M52 30h64v39H52z" />
                    <path fill="var(--brand-ink)" d="m-6 32 29-32h70l30 32H50L25 6 1 32Z" />
                    <g transform="translate(35 4) skewX(42)" fill="var(--brand-mid)" stroke="var(--brand-muted)" strokeWidth="1">
                        <path d="M0 0h58v24H0z" />
                        <path d="M14 0v24M29 0v24M44 0v24M0 12h58" />
                    </g>
                    <path fill="var(--brand)" d="M21 19h9v10h-9zM9 40h12v13H9zm22 0h12v29H31zm33 0h12v13H64zm26 0h12v13H90z" />
                    <path fill="var(--gold)" d="M11 42h8v9h-8zm55 0h8v9h-8z" />
                </g>
                <path id="village-fir" d="M0 0 16-40H8l13-30h-6l10-28 11 28h-7l13 30h-8L50 0H28v16h-6V0Z" />
            </defs>
            <g stroke="var(--gold)" fill="none">
                <circle cx="340" cy="92" r="80" opacity=".2" />
                <circle cx="340" cy="92" r="61" opacity=".5" />
                <circle cx="340" cy="92" r="42" fill="var(--gold)" />
            </g>
            <path fill="var(--brand-mid)" d="M0 125 72 56l22 18 60-55 93 92 28-22 28 19 32-25 38 30 68-64 39 34v169H0Z" />
            <path fill="var(--brand-accent)" d="m154 19 93 92-23 17-57-67-13-11-24 27-21 7-9 19-28-47 22 18Z" />
            <path fill="var(--brand-light)" d="m154 19 46 45-32-17 5 16-23-19-13 15-2-8-29 12Z" />
            <path fill="var(--brand-accent)" d="m441 49-68 64-38-30 26 43 41 1Z" />
            <path fill="var(--brand-light)" d="m441 49 39 34-31-13 3 12-14-12-19 15 6-12-22 12Z" />
            <path fill="var(--brand)" d="m0 70 105 38 118 16 82 28 105-41 70 21v120H0Z" />
            <path fill="var(--brand-step-5)" d="M0 150q86 42 212 8T480 91v161H0Z" />
            <g fill="var(--brand-deep)">
                <use href="#village-fir" transform="translate(12 161) scale(.6)" />
                <use href="#village-fir" transform="translate(42 179) scale(.9)" />
                <use href="#village-fir" transform="translate(354 156) scale(.48)" />
                <use href="#village-fir" transform="translate(372 151) scale(.68)" />
                <use href="#village-fir" transform="translate(392 141) scale(.44)" />
            </g>
            <use href="#village-house" transform="translate(100 119) scale(.73)" />
            <use href="#village-house" transform="translate(290 111) scale(.62)" />
            <path fill="var(--brand-accent)" d="M0 144c156 3 258 72 480 35v73H0Z" />
            <path fill="var(--brand-mid)" d="M0 214c187 10 329-76 480-80v118H0Z" />
            <use href="#village-house" transform="translate(178 139) scale(1.15)" />
            <path fill="var(--brand)" d="M0 207c108-38 218-6 313 10s137-5 167-6v41H0Z" />
            <path fill="var(--brand-deep)" d="M0 239c171 27 286-43 480-48v61H0Z" />
            <g fill="var(--brand-ink)">
                <use href="#village-fir" transform="translate(18 233) scale(1.3)" />
                <use href="#village-fir" transform="translate(73 236) scale(.83)" />
                <use href="#village-fir" transform="translate(344 250) scale(.76)" />
                <use href="#village-fir" transform="translate(368 248) scale(1.06)" />
                <use href="#village-fir" transform="translate(408 234) scale(1.42)" />
                <path d="M0 206q115 7 160 46H0Zm300 46q80-27 180-40v40Z" />
            </g>
        </svg>
    )
}
