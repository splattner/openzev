import type { InputFactory, InputProps, MantineTheme, MantineThemeOverride } from '@mantine/core'
import { generatedTheme } from '../styles/generatedTheme'
import { closePopupOnEscape } from './popupKeyboard'
import { Z_POPOVER } from './zLayers'

/** Mantine and FormModal both portal overlays to document.body. Keep all
 * popup components above the modal so nested pickers remain usable.
 * See z-layers.test.ts.
 *
 * The generated theme supplies colours and the body font. Single-line fields
 * share native control dimensions at every size. Mantine still sizes calendars,
 * options and icons and controls focus, error, success and disabled states.
 */
const overlay = { zIndex: Z_POPOVER }

const INPUT_WRAPPER_ORDER: ('label' | 'input' | 'description' | 'error')[] = [
  'label',
  'input',
  'description',
  'error',
]

/** Field-box vars; skipped for Textarea so multiline fields keep growing. */
const fieldInputVars = (_theme: MantineTheme, props: InputProps, ctx?: InputFactory['ctx']) => {
  if (props.multiline || props.__staticSelector === 'Textarea') return {}

  const hasStateBorder = (props.error && props.withErrorStyles !== false)
    || (props.success && props.withSuccessStyles !== false)
  return {
    wrapper: {
      '--input-height': 'var(--field-height)',
      '--input-fz': 'var(--field-font-size)',
      '--input-radius': 'var(--field-radius)',
      '--input-padding': props.variant === 'unstyled' ? undefined : 'var(--field-padding-inline)',
      '--input-margin-top': ctx?.offsetTop ? 'var(--field-gap)' : undefined,
      '--input-margin-bottom': ctx?.offsetBottom ? 'var(--field-gap)' : undefined,
      // Error/success borders are set on this same wrapper. An unconditional
      // inline variable would mask them, even with the native CSS fixed.
      '--input-bd': !hasStateBorder && (!props.variant || props.variant === 'default')
        ? 'var(--border-strong)'
        : undefined,
    },
  }
}

export const mantineTheme: MantineThemeOverride = {
  ...generatedTheme,
  defaultRadius: 'md',
  // Overlays share the app's depth scale (`--shadow-*` from design/tokens.json).
  shadows: { sm: 'var(--shadow-raised)', md: 'var(--shadow-overlay)' },
  components: {
    Popover: { defaultProps: overlay },
    Menu: { defaultProps: overlay },
    Tooltip: { defaultProps: overlay },
    Autocomplete: { defaultProps: { comboboxProps: overlay } },
    Select: { defaultProps: { comboboxProps: overlay } },
    MultiSelect: { defaultProps: { comboboxProps: overlay } },
    DatePickerInput: { defaultProps: { popoverProps: { ...overlay, returnFocus: true }, onKeyDown: closePopupOnEscape } },
    Input: {
      vars: fieldInputVars,
      styles: (_theme: MantineTheme, props: InputProps) => props.multiline || props.__staticSelector === 'Textarea'
        ? {}
        : { input: { lineHeight: 'var(--field-line-height)' } },
    },
    InputWrapper: {
      defaultProps: { inputWrapperOrder: INPUT_WRAPPER_ORDER },
      vars: () => ({
        label: { '--input-label-size': 'var(--field-label-size)' },
        description: { '--input-description-size': 'var(--field-help-size)' },
        error: { '--input-error-size': 'var(--field-help-size)' },
      }),
      styles: {
        label: { fontWeight: 'var(--field-label-weight)', marginBottom: 'var(--field-gap)', color: 'var(--text-body)' },
        description: { color: 'var(--text-muted)', lineHeight: 'var(--field-line-height)' },
      },
    },
  },
}
