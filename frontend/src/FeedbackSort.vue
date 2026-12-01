<script setup>
import {Heart} from 'lucide-vue-next';

const sort = defineModel({type: String, required: true});
defineProps({disabled: Boolean});
</script>

<template>
  <div class="feedback-sort" role="group" aria-label="Sort feedback">
    <button type="button" class="btn btn-sm" :class="sort === 'latest' ? 'btn-primary' : 'btn-light'"
      :aria-pressed="sort === 'latest'" :disabled="disabled" @click="sort = 'latest'">Latest</button>
    <button type="button" class="btn btn-sm" :class="sort === 'liked' ? 'btn-primary' : 'btn-light'"
      :aria-pressed="sort === 'liked'" :disabled="disabled" @click="sort = 'liked'">
      <Heart :size="14" aria-hidden="true"/> Most liked
    </button>
  </div>
</template>

<style scoped>
.feedback-sort { display: inline-flex; flex-wrap: wrap; gap: .35rem; }
.feedback-sort button { display: inline-flex; align-items: center; gap: .35rem; min-height: 36px; }
</style>
