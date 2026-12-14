<template>
  <div class="class-selector">
    <!-- Main class buttons -->
    <div class="main-classes">
      <button
        v-for="cls in mainClasses"
        :key="cls.value"
        class="class-button"
        :class="{ selected: isSelected(cls.value) }"
        :aria-pressed="isSelected(cls.value)"
        :style="{ '--class-color': cls.color }"
        type="button"
        @click="selectClass(cls.value)"
      >
        <span class="class-swatch" aria-hidden="true"></span>
        <span class="class-label">{{ cls.label }}</span>
      </button>
    </div>

    <!-- Subclass selector (shown when multi-class is selected) -->
    <div v-if="showSubclasses" class="subclass-section">
      <!-- Subclass slots display -->
      <div class="subclass-slots">
        <div class="subclass-slots-label">{{ $t('cardEditor.classSelector.selectedSubclasses') }}</div>
        <div class="slots-container">
          <div
            v-for="i in maxSubclassCount"
            :key="i"
            class="subclass-slot"
            :class="{ filled: selectedSubclassAt(i - 1) }"
            :style="{ '--class-color': classColors[currentSubclasses[i - 1]] }"
            @click="removeSubclassAt(i - 1)"
          >
            <span v-if="selectedSubclassAt(i - 1)" class="slot-content">
              <span class="slot-position">{{ i }}</span>
              <span class="slot-label">{{ getSubclassLabel(i - 1) }}</span>
            </span>
            <span v-else class="slot-empty">{{ i }}</span>
          </div>
        </div>
      </div>

      <!-- Available subclasses to select -->
      <div class="subclass-label">{{ $t('cardEditor.classSelector.selectSubclasses') }}</div>
      <div class="subclass-buttons">
        <button
          v-for="cls in availableSubclasses"
          :key="cls.value"
          class="subclass-button"
          :class="{
            selected: isSubclassSelected(cls.value),
            disabled: !isSubclassSelected(cls.value) && currentSubclasses.length >= maxSubclassCount
          }"
          :aria-pressed="isSubclassSelected(cls.value)"
          :style="{ '--class-color': cls.color }"
          type="button"
          @click="toggleSubclass(cls.value)"
          :disabled="!isSubclassSelected(cls.value) && currentSubclasses.length >= maxSubclassCount"
        >
          <span class="subclass-label">{{ cls.label }}</span>
        </button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

const { t } = useI18n();

interface ClassOption {
  value: string;
  label: string;
  color: string;
}

const props = defineProps<{
  value: string;
  subclasses?: string[];
  maxSubclasses?: number;
}>();

const emit = defineEmits<{
  'update:value': [value: string];
  'update:subclasses': [value: string[]];
}>();

// Arkham Horror class colors
const classColors: Record<string, string> = {
  '守护者': '#316BCF',
  '探求者': '#D4A635',
  '流浪者': '#378E31',
  '潜修者': '#6B2D75',
  '生存者': '#C73E3A',
  '中立': '#A0A0A0',
  '弱点': '#1A1A1A',
  '多职阶': '#E5A53A'
};

const mainClasses: ClassOption[] = [
  { value: '守护者', label: t('cardEditor.classSelector.guardian'), color: classColors['守护者'] },
  { value: '探求者', label: t('cardEditor.classSelector.seeker'), color: classColors['探求者'] },
  { value: '流浪者', label: t('cardEditor.classSelector.rogue'), color: classColors['流浪者'] },
  { value: '潜修者', label: t('cardEditor.classSelector.mystic'), color: classColors['潜修者'] },
  { value: '生存者', label: t('cardEditor.classSelector.survivor'), color: classColors['生存者'] },
  { value: '中立', label: t('cardEditor.classSelector.neutral'), color: classColors['中立'] },
  { value: '弱点', label: t('cardEditor.classSelector.weakness'), color: classColors['弱点'] },
  { value: '多职阶', label: t('cardEditor.classSelector.multiclass'), color: classColors['多职阶'] }
];

const availableSubclasses = computed(() => {
  return mainClasses.filter(c =>
    !['中立', '弱点', '多职阶'].includes(c.value)
  );
});

const showSubclasses = computed(() => props.value === '多职阶');

const maxSubclassCount = computed(() => props.maxSubclasses || 3);

const currentSubclasses = computed(() => props.subclasses || []);

function isSelected(value: string): boolean {
  return props.value === value;
}

function isSubclassSelected(value: string): boolean {
  return currentSubclasses.value.includes(value);
}

function selectedSubclassAt(index: number): string | null {
  return currentSubclasses.value[index] || null;
}

function getSubclassLabel(index: number): string {
  const value = currentSubclasses.value[index];
  if (!value) return '';
  const cls = mainClasses.find(c => c.value === value);
  return cls ? cls.label : value;
}

function removeSubclassAt(index: number): void {
  const value = currentSubclasses.value[index];
  if (value) {
    const newSubclasses = [...currentSubclasses.value];
    newSubclasses.splice(index, 1);
    emit('update:subclasses', newSubclasses);
  }
}

function selectClass(value: string) {
  emit('update:value', value);
  if (value !== '多职阶') {
    emit('update:subclasses', []);
  }
}

function toggleSubclass(value: string) {
  const current = [...(props.subclasses || [])];
  const index = current.indexOf(value);

  if (index >= 0) {
    // Remove the subclass
    current.splice(index, 1);
  } else if (current.length < maxSubclassCount.value) {
    // Add the subclass
    current.push(value);
  }

  // Emit the updated array to trigger reactive update
  emit('update:subclasses', current);
}

</script>

<style scoped>
.class-selector {
  width: 100%;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.main-classes,
.subclass-buttons {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 102px), 1fr));
  gap: 8px;
}

.class-button,
.subclass-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  padding: 6px;
  border: 1px solid var(--line-2);
  border-radius: 7px;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: background var(--dur), border-color var(--dur);
  background: var(--bg-2);
  color: var(--fg);
}

.class-button:hover,
.subclass-button:hover:not(:disabled) {
  border-color: var(--blue);
}

.class-button.selected,
.subclass-button.selected,
.subclass-slot.filled {
  border-color: color-mix(in srgb, var(--class-color) 72%, var(--fg));
  background: color-mix(in srgb, var(--class-color) 17%, var(--bg-2));
  color: var(--fg);
  font-weight: 650;
}

.class-swatch {
  width: 9px;
  height: 9px;
  background: var(--class-color);
  border-radius: 50%;
  margin-right: 3px;
}

.class-label {
  font-size: 12px;
}

.subclass-section {
  padding: 12px;
  background: var(--bg-3);
  border-radius: 10px;
  border: 1px solid var(--line);
}

/* Subclass slots */
.subclass-slots {
  margin-bottom: 12px;
}

.subclass-slots-label {
  font-size: 12px;
  color: var(--fg);
  margin-bottom: 8px;
}

.slots-container {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.subclass-slot {
  flex: 1;
  min-height: 36px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: 2px dashed var(--line);
  border-radius: 8px;
  background: var(--bg-2);
  font-size: 12px;
  transition: all 0.2s ease;
}

.subclass-slot.filled {
  border-style: solid;
  cursor: pointer;
}

.subclass-slot.filled:hover {
  opacity: 0.8;
  transform: scale(0.98);
}

.slot-content {
  display: flex;
  align-items: center;
  gap: 4px;
}

.slot-position {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: var(--bg-3);
  font-size: 10px;
  font-weight: bold;
}

.slot-empty {
  color: var(--fg-3);
  font-weight: bold;
}

.subclass-label {
  font-size: 12px;
  color: var(--fg);
  margin-bottom: 8px;
}

.subclass-button.disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.subclass-button .subclass-label {
  margin: 0;
}

/* Mobile responsive */
@media (max-width: 768px) {
  .class-button {
    padding: 5px 8px;
    font-size: 12px;
  }


  .class-label {
    font-size: 11px;
  }

  .slots-container {
    flex-direction: column;
    gap: 6px;
  }

  .subclass-slot {
    min-height: 32px;
  }
}
</style>
