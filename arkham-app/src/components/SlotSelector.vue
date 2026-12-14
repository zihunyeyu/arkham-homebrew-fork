<template>
  <div class="slot-selector">
    <button
      v-for="slot in slots"
      :key="slot.value"
      type="button"
      class="slot-button"
      :aria-pressed="value === slot.value"
      :class="{ selected: value === slot.value }"
      @click="selectSlot(slot.value)"
    >
      <span class="slot-emoji" aria-hidden="true">{{ slot.emoji }}</span>
      <span class="slot-label">{{ slot.label }}</span>
    </button>
  </div>
</template>

<script setup lang="ts">
import { useI18n } from 'vue-i18n';

const { t } = useI18n();

interface SlotOption {
  value: string;
  label: string;
  emoji: string;
}

const props = defineProps<{
  value: string;
}>();

const emit = defineEmits<{
  'update:value': [value: string];
}>();

const slots: SlotOption[] = [
  { value: '盟友', label: t('cardEditor.slotSelector.ally'), emoji: '👤' },
  { value: '身体', label: t('cardEditor.slotSelector.body'), emoji: '👕' },
  { value: '饰品', label: t('cardEditor.slotSelector.accessory'), emoji: '💍' },
  { value: '手部', label: t('cardEditor.slotSelector.hand'), emoji: '✋' },
  { value: '双手', label: t('cardEditor.slotSelector.twoHands'), emoji: '🙌' },
  { value: '法术', label: t('cardEditor.slotSelector.arcane'), emoji: '✨' },
  { value: '双法术', label: t('cardEditor.slotSelector.twoArcane'), emoji: '🌟' },
  { value: '塔罗', label: t('cardEditor.slotSelector.tarot'), emoji: '🃏' }
];

function selectSlot(value: string) {
  // Toggle: if already selected, clear; otherwise select
  if (props.value === value) {
    emit('update:value', '');
  } else {
    emit('update:value', value);
  }
}
</script>

<style scoped>
.slot-selector {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.slot-button {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 6px 12px;
  width: 120px;
  flex-shrink: 0;
  border: 1px solid var(--line-2);
  border-radius: var(--r);
  background: var(--bg-3);
  color: var(--fg);
  font-size: var(--fs-sm);
  font-weight: 500;
  cursor: pointer;
  transition: background-color var(--dur), border-color var(--dur);
}

.slot-button:hover,
.slot-button:focus-visible {
  background: var(--bg-4);
  border-color: var(--blue);
}

.slot-button.selected {
  background: var(--blue-bg);
  border-color: var(--blue);
  color: var(--blue);
  font-weight: 650;
}

.slot-emoji {
  font-size: 14px;
}

/* Mobile responsive */
@media (max-width: 768px) {
  .slot-button {
    padding: 5px 8px;
    font-size: 12px;
  }

  .slot-emoji {
    font-size: 12px;
  }
}
</style>
