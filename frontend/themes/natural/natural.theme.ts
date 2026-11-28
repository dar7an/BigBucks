// The natural theme. `astryx experimental theme editor` wrote this file once and never changes it again.
// The checked settings live in natural.settings.json and the generated natural.settings.ts;
// change them with `astryx experimental theme editor set natural ...`. Add your own changes below: they win over the settings.
import {defineTheme} from '@astryxdesign/core/theme';
import {naturalSettings} from './natural.settings';

export const naturalTheme = defineTheme({
  extends: naturalSettings,
  name: 'natural',
});
