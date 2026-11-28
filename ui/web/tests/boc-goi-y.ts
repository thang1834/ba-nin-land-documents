// Bọc một thành phần có UTooltip trong TooltipProvider (trong ứng dụng do UApp cấp) để mount riêng trong test (28/11/2026): props đi qua
// attrs (setProps vẫn dùng được), slot chuyển nguyên; sự kiện và hàm expose của thành phần lấy qua wrapper.findComponent(<thành phần>).
import { defineComponent, h, type Component } from 'vue'
import { TooltipProvider } from 'reka-ui'

export function bocGoiY<C extends Component>(c: C): C {
  return defineComponent({
    inheritAttrs: false,
    setup: (_, { attrs, slots }) => () => h(TooltipProvider, null, () => h(c as Component, { ...attrs }, slots)),
  }) as unknown as C
}
