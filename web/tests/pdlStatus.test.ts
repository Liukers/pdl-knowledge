import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import PdlStatus from "@/components/PdlStatus/index.vue";

describe("PdlStatus", () => {
  it("renders text with a neutral tone by default", () => {
    const wrapper = mount(PdlStatus, { props: { label: "等待处理" } });
    expect(wrapper.text()).toBe("等待处理");
    expect(wrapper.classes()).toContain("is-neutral");
  });

  it("updates semantic tone without replacing the text", async () => {
    const wrapper = mount(PdlStatus, {
      props: { label: "正常", tone: "success" }
    });
    expect(wrapper.classes()).toContain("is-success");
    await wrapper.setProps({ label: "处理失败", tone: "danger" });
    expect(wrapper.text()).toBe("处理失败");
    expect(wrapper.classes()).toContain("is-danger");
  });
});
