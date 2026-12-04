/** 内置组件注册（FR-039）：date / status / time / countdown / pet / oubu / voice，另含 background 场景。 */

import { registerComponent } from '../schema/registry';
import { CountdownComponent } from './countdown';
import { DateComponent } from './date';
import { GreetingComponent } from './greeting';
import { OubuPetComponent } from './oubu_pet';
import { PetComponent } from './pet';
import { SceneComponent } from './scene';
import { StatusComponent } from './status';
import { TimeComponent } from './time';
import { VoiceComponent } from './voice';

export function registerDefaultComponents(): void {
  registerComponent('date', DateComponent);
  registerComponent('status', StatusComponent);
  registerComponent('time', TimeComponent);
  registerComponent('countdown', CountdownComponent);
  registerComponent('pet', PetComponent);
  registerComponent('oubu', OubuPetComponent);
  registerComponent('voice', VoiceComponent);
  registerComponent('greeting', GreetingComponent);
  registerComponent('scene', SceneComponent);
}

export {
  CountdownComponent,
  DateComponent,
  GreetingComponent,
  OubuPetComponent,
  PetComponent,
  SceneComponent,
  StatusComponent,
  TimeComponent,
  VoiceComponent,
};
