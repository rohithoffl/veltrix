import { useTheme } from '../lib/theme';
import { Icon } from './Icon';

/** Switches between dark and light. The choice is remembered on this device. */
export function ModeToggle({ className = 'quiet' }) {
  const { mode, toggleMode } = useTheme();
  const next = mode === 'dark' ? 'light' : 'dark';
  return (
    <button type="button" className={`${className} mode-toggle`} onClick={toggleMode} aria-label={`Switch to ${next} mode`} title={`Switch to ${next} mode`}>
      <Icon name={mode === 'dark' ? 'sun' : 'moon'} size={18} className="" />
    </button>
  );
}
