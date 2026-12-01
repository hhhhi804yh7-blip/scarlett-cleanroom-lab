"""Live Windows + Vulkan 1.x GPU telemetry and SPIR-V compute execution probe."""

from __future__ import annotations

import ctypes
from ctypes import byref, c_char_p, c_float, c_int32, c_size_t, c_uint32, c_uint64, c_void_p, pointer, sizeof
from dataclasses import asdict, dataclass
import os
import re
import subprocess
import time
from typing import Any

# Vulkan constants (64-bit Windows ABI)
VK_SUCCESS = 0
VK_STRUCTURE_TYPE_APPLICATION_INFO = 0
VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO = 1
VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO = 2
VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO = 3
VK_STRUCTURE_TYPE_SUBMIT_INFO = 4
VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO = 5
VK_STRUCTURE_TYPE_FENCE_CREATE_INFO = 8
VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO = 12
VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO = 16
VK_STRUCTURE_TYPE_PIPELINE_CACHE_CREATE_INFO = 17
VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO = 18
VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO = 29
VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO = 30
VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO = 32
VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO = 33
VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO = 34
VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET = 35
VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO = 39
VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO = 40
VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO = 42
VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MEMORY_PROPERTIES_2 = 1000059006
VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MEMORY_BUDGET_PROPERTIES_EXT = 1000237000

VK_QUEUE_COMPUTE_BIT = 0x00000002
VK_SHADER_STAGE_COMPUTE_BIT = 0x00000020
VK_BUFFER_USAGE_STORAGE_BUFFER_BIT = 0x00000020
VK_DESCRIPTOR_TYPE_STORAGE_BUFFER = 7
VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT = 0x00000001
VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT = 0x00000002
VK_MEMORY_PROPERTY_HOST_COHERENT_BIT = 0x00000004
VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT = 0x00000002
VK_COMMAND_BUFFER_LEVEL_PRIMARY = 0
VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT = 0x00000001
VK_PIPELINE_BIND_POINT_COMPUTE = 1
VK_WHOLE_SIZE = 0xFFFFFFFFFFFFFFFF
VK_API_VERSION_1_3 = (1 << 22) | (3 << 12)


class VkApplicationInfo(ctypes.Structure):
    _fields_ = [
        ("sType", c_uint32),
        ("pNext", c_void_p),
        ("pApplicationName", c_char_p),
        ("applicationVersion", c_uint32),
        ("pEngineName", c_char_p),
        ("engineVersion", c_uint32),
        ("apiVersion", c_uint32),
    ]


class VkInstanceCreateInfo(ctypes.Structure):
    _fields_ = [
        ("sType", c_uint32),
        ("pNext", c_void_p),
        ("flags", c_uint32),
        ("pApplicationInfo", ctypes.POINTER(VkApplicationInfo)),
        ("enabledLayerCount", c_uint32),
        ("ppEnabledLayerNames", ctypes.POINTER(c_char_p)),
        ("enabledExtensionCount", c_uint32),
        ("ppEnabledExtensionNames", ctypes.POINTER(c_char_p)),
    ]


class VkExtensionProperties(ctypes.Structure):
    _fields_ = [
        ("extensionName", ctypes.c_char * 256),
        ("specVersion", c_uint32),
    ]


class VkQueueFamilyProperties(ctypes.Structure):
    _fields_ = [
        ("queueFlags", c_uint32),
        ("queueCount", c_uint32),
        ("timestampValidBits", c_uint32),
        ("minImageTransferGranularity", c_uint32 * 3),
    ]


class VkPhysicalDeviceProperties(ctypes.Structure):
    _fields_ = [
        ("apiVersion", c_uint32),
        ("driverVersion", c_uint32),
        ("vendorID", c_uint32),
        ("deviceID", c_uint32),
        ("deviceType", c_uint32),
        ("deviceName", ctypes.c_char * 256),
        ("pipelineCacheUUID", ctypes.c_ubyte * 16),
        ("limits_and_sparse", ctypes.c_ubyte * 528),
    ]


class VkMemoryType(ctypes.Structure):
    _fields_ = [
        ("propertyFlags", c_uint32),
        ("heapIndex", c_uint32),
    ]


class VkMemoryHeap(ctypes.Structure):
    _fields_ = [
        ("size", c_uint64),
        ("flags", c_uint32),
    ]


class VkPhysicalDeviceMemoryProperties(ctypes.Structure):
    _fields_ = [
        ("memoryTypeCount", c_uint32),
        ("memoryTypes", VkMemoryType * 32),
        ("memoryHeapCount", c_uint32),
        ("memoryHeaps", VkMemoryHeap * 16),
    ]


class VkPhysicalDeviceMemoryBudgetPropertiesEXT(ctypes.Structure):
    _fields_ = [
        ("sType", c_uint32),
        ("pNext", c_void_p),
        ("heapBudget", c_uint64 * 16),
        ("heapUsage", c_uint64 * 16),
    ]


class VkPhysicalDeviceMemoryProperties2(ctypes.Structure):
    _fields_ = [
        ("sType", c_uint32),
        ("pNext", c_void_p),
        ("memoryProperties", VkPhysicalDeviceMemoryProperties),
    ]


class VkDeviceQueueCreateInfo(ctypes.Structure):
    _fields_ = [
        ("sType", c_uint32),
        ("pNext", c_void_p),
        ("flags", c_uint32),
        ("queueFamilyIndex", c_uint32),
        ("queueCount", c_uint32),
        ("pQueuePriorities", ctypes.POINTER(c_float)),
    ]


class VkDeviceCreateInfo(ctypes.Structure):
    _fields_ = [
        ("sType", c_uint32),
        ("pNext", c_void_p),
        ("flags", c_uint32),
        ("queueCreateInfoCount", c_uint32),
        ("pQueueCreateInfos", ctypes.POINTER(VkDeviceQueueCreateInfo)),
        ("enabledLayerCount", c_uint32),
        ("ppEnabledLayerNames", ctypes.POINTER(c_char_p)),
        ("enabledExtensionCount", c_uint32),
        ("ppEnabledExtensionNames", ctypes.POINTER(c_char_p)),
        ("pEnabledFeatures", c_void_p),
    ]


class VkBufferCreateInfo(ctypes.Structure):
    _fields_ = [
        ("sType", c_uint32),
        ("pNext", c_void_p),
        ("flags", c_uint32),
        ("size", c_uint64),
        ("usage", c_uint32),
        ("sharingMode", c_uint32),
        ("queueFamilyIndexCount", c_uint32),
        ("pQueueFamilyIndices", ctypes.POINTER(c_uint32)),
    ]


class VkMemoryRequirements(ctypes.Structure):
    _fields_ = [
        ("size", c_uint64),
        ("alignment", c_uint64),
        ("memoryTypeBits", c_uint32),
    ]


class VkMemoryAllocateInfo(ctypes.Structure):
    _fields_ = [
        ("sType", c_uint32),
        ("pNext", c_void_p),
        ("allocationSize", c_uint64),
        ("memoryTypeIndex", c_uint32),
    ]


class VkDescriptorSetLayoutBinding(ctypes.Structure):
    _fields_ = [
        ("binding", c_uint32),
        ("descriptorType", c_uint32),
        ("descriptorCount", c_uint32),
        ("stageFlags", c_uint32),
        ("pImmutableSamplers", c_void_p),
    ]


class VkDescriptorSetLayoutCreateInfo(ctypes.Structure):
    _fields_ = [
        ("sType", c_uint32),
        ("pNext", c_void_p),
        ("flags", c_uint32),
        ("bindingCount", c_uint32),
        ("pBindings", ctypes.POINTER(VkDescriptorSetLayoutBinding)),
    ]


class VkPipelineLayoutCreateInfo(ctypes.Structure):
    _fields_ = [
        ("sType", c_uint32),
        ("pNext", c_void_p),
        ("flags", c_uint32),
        ("setLayoutCount", c_uint32),
        ("pSetLayouts", ctypes.POINTER(c_uint64)),
        ("pushConstantRangeCount", c_uint32),
        ("pPushConstantRanges", c_void_p),
    ]


class VkShaderModuleCreateInfo(ctypes.Structure):
    _fields_ = [
        ("sType", c_uint32),
        ("pNext", c_void_p),
        ("flags", c_uint32),
        ("codeSize", c_size_t),
        ("pCode", ctypes.POINTER(c_uint32)),
    ]


class VkPipelineCacheCreateInfo(ctypes.Structure):
    _fields_ = [
        ("sType", c_uint32),
        ("pNext", c_void_p),
        ("flags", c_uint32),
        ("initialDataSize", c_size_t),
        ("pInitialData", c_void_p),
    ]


class VkPipelineShaderStageCreateInfo(ctypes.Structure):
    _fields_ = [
        ("sType", c_uint32),
        ("pNext", c_void_p),
        ("flags", c_uint32),
        ("stage", c_uint32),
        ("module", c_uint64),
        ("pName", c_char_p),
        ("pSpecializationInfo", c_void_p),
    ]


class VkComputePipelineCreateInfo(ctypes.Structure):
    _fields_ = [
        ("sType", c_uint32),
        ("pNext", c_void_p),
        ("flags", c_uint32),
        ("stage", VkPipelineShaderStageCreateInfo),
        ("layout", c_uint64),
        ("basePipelineHandle", c_uint64),
        ("basePipelineIndex", c_int32),
    ]


class VkDescriptorPoolSize(ctypes.Structure):
    _fields_ = [
        ("type", c_uint32),
        ("descriptorCount", c_uint32),
    ]


class VkDescriptorPoolCreateInfo(ctypes.Structure):
    _fields_ = [
        ("sType", c_uint32),
        ("pNext", c_void_p),
        ("flags", c_uint32),
        ("maxSets", c_uint32),
        ("poolSizeCount", c_uint32),
        ("pPoolSizes", ctypes.POINTER(VkDescriptorPoolSize)),
    ]


class VkDescriptorSetAllocateInfo(ctypes.Structure):
    _fields_ = [
        ("sType", c_uint32),
        ("pNext", c_void_p),
        ("descriptorPool", c_uint64),
        ("descriptorSetCount", c_uint32),
        ("pSetLayouts", ctypes.POINTER(c_uint64)),
    ]


class VkDescriptorBufferInfo(ctypes.Structure):
    _fields_ = [
        ("buffer", c_uint64),
        ("offset", c_uint64),
        ("range", c_uint64),
    ]


class VkWriteDescriptorSet(ctypes.Structure):
    _fields_ = [
        ("sType", c_uint32),
        ("pNext", c_void_p),
        ("dstSet", c_uint64),
        ("dstBinding", c_uint32),
        ("dstArrayElement", c_uint32),
        ("descriptorCount", c_uint32),
        ("descriptorType", c_uint32),
        ("pImageInfo", c_void_p),
        ("pBufferInfo", ctypes.POINTER(VkDescriptorBufferInfo)),
        ("pTexelBufferView", c_void_p),
    ]


class VkCommandPoolCreateInfo(ctypes.Structure):
    _fields_ = [
        ("sType", c_uint32),
        ("pNext", c_void_p),
        ("flags", c_uint32),
        ("queueFamilyIndex", c_uint32),
    ]


class VkCommandBufferAllocateInfo(ctypes.Structure):
    _fields_ = [
        ("sType", c_uint32),
        ("pNext", c_void_p),
        ("commandPool", c_uint64),
        ("level", c_uint32),
        ("commandBufferCount", c_uint32),
    ]


class VkCommandBufferBeginInfo(ctypes.Structure):
    _fields_ = [
        ("sType", c_uint32),
        ("pNext", c_void_p),
        ("flags", c_uint32),
        ("pInheritanceInfo", c_void_p),
    ]


class VkFenceCreateInfo(ctypes.Structure):
    _fields_ = [
        ("sType", c_uint32),
        ("pNext", c_void_p),
        ("flags", c_uint32),
    ]


class VkSubmitInfo(ctypes.Structure):
    _fields_ = [
        ("sType", c_uint32),
        ("pNext", c_void_p),
        ("waitSemaphoreCount", c_uint32),
        ("pWaitSemaphores", c_void_p),
        ("pWaitDstStageMask", c_void_p),
        ("commandBufferCount", c_uint32),
        ("pCommandBuffers", ctypes.POINTER(c_uint64)),
        ("signalSemaphoreCount", c_uint32),
        ("pSignalSemaphores", c_void_p),
    ]


CRITICAL_60FPS_EXTENSIONS = [
    "VK_EXT_descriptor_buffer",
    "VK_EXT_descriptor_heap",
    "VK_EXT_graphics_pipeline_library",
    "VK_EXT_memory_budget",
    "VK_EXT_memory_decompression",
    "VK_KHR_ray_query",
    "VK_KHR_ray_tracing_pipeline",
    "VK_NV_ray_tracing_invocation_reorder",
    "VK_KHR_synchronization2",
    "VK_KHR_timeline_semaphore",
    "VK_KHR_unified_image_layouts",
]


@dataclass
class GpuTelemetry:
    device_name: str
    vendor_id: str
    device_id: str
    vulkan_api_version: str
    driver_version_raw: int
    nvidia_smi_name: str | None
    nvidia_vram_mib: int | None
    nvidia_driver: str | None
    pcie_gen: int | None
    pcie_width: int | None
    device_local_heap_bytes: int
    bar_device_host_visible_bytes: int
    rebar_enabled: bool
    live_vram_budget_bytes: int | None
    live_vram_usage_bytes: int | None
    subgroup_size: int | None
    min_subgroup_size: int | None
    max_subgroup_size: int | None
    supported_60fps_extensions: dict[str, bool]
    loader_warnings: list[str]
    findings: list[str]


def _check_vk(res: int, op: str) -> None:
    if res != VK_SUCCESS:
        raise RuntimeError(f"Vulkan call '{op}' failed with VkResult={res}")


def _decode_vk_version(ver: int) -> str:
    major = (ver >> 22) & 0x7F
    minor = (ver >> 12) & 0x3FF
    patch = ver & 0xFFF
    return f"{major}.{minor}.{patch}"


def _bind_vk_functions(vk: ctypes.WinDLL) -> None:
    sigs: dict[str, tuple[list[Any], Any]] = {
        "vkCreateInstance": ([ctypes.POINTER(VkInstanceCreateInfo), c_void_p, ctypes.POINTER(c_uint64)], c_int32),
        "vkDestroyInstance": ([c_uint64, c_void_p], None),
        "vkEnumeratePhysicalDevices": ([c_uint64, ctypes.POINTER(c_uint32), ctypes.POINTER(c_uint64)], c_int32),
        "vkGetPhysicalDeviceProperties": ([c_uint64, ctypes.POINTER(VkPhysicalDeviceProperties)], None),
        "vkGetPhysicalDeviceQueueFamilyProperties": ([c_uint64, ctypes.POINTER(c_uint32), ctypes.POINTER(VkQueueFamilyProperties)], None),
        "vkEnumerateDeviceExtensionProperties": ([c_uint64, c_char_p, ctypes.POINTER(c_uint32), ctypes.POINTER(VkExtensionProperties)], c_int32),
        "vkGetPhysicalDeviceMemoryProperties2": ([c_uint64, ctypes.POINTER(VkPhysicalDeviceMemoryProperties2)], None),
        "vkCreateDevice": ([c_uint64, ctypes.POINTER(VkDeviceCreateInfo), c_void_p, ctypes.POINTER(c_uint64)], c_int32),
        "vkDestroyDevice": ([c_uint64, c_void_p], None),
        "vkGetDeviceQueue": ([c_uint64, c_uint32, c_uint32, ctypes.POINTER(c_uint64)], None),
        "vkCreateBuffer": ([c_uint64, ctypes.POINTER(VkBufferCreateInfo), c_void_p, ctypes.POINTER(c_uint64)], c_int32),
        "vkDestroyBuffer": ([c_uint64, c_uint64, c_void_p], None),
        "vkGetBufferMemoryRequirements": ([c_uint64, c_uint64, ctypes.POINTER(VkMemoryRequirements)], None),
        "vkAllocateMemory": ([c_uint64, ctypes.POINTER(VkMemoryAllocateInfo), c_void_p, ctypes.POINTER(c_uint64)], c_int32),
        "vkFreeMemory": ([c_uint64, c_uint64, c_void_p], None),
        "vkBindBufferMemory": ([c_uint64, c_uint64, c_uint64, c_uint64], c_int32),
        "vkMapMemory": ([c_uint64, c_uint64, c_uint64, c_uint64, c_uint32, ctypes.POINTER(c_void_p)], c_int32),
        "vkUnmapMemory": ([c_uint64, c_uint64], None),
        "vkCreateDescriptorSetLayout": ([c_uint64, ctypes.POINTER(VkDescriptorSetLayoutCreateInfo), c_void_p, ctypes.POINTER(c_uint64)], c_int32),
        "vkDestroyDescriptorSetLayout": ([c_uint64, c_uint64, c_void_p], None),
        "vkCreatePipelineLayout": ([c_uint64, ctypes.POINTER(VkPipelineLayoutCreateInfo), c_void_p, ctypes.POINTER(c_uint64)], c_int32),
        "vkDestroyPipelineLayout": ([c_uint64, c_uint64, c_void_p], None),
        "vkCreateShaderModule": ([c_uint64, ctypes.POINTER(VkShaderModuleCreateInfo), c_void_p, ctypes.POINTER(c_uint64)], c_int32),
        "vkDestroyShaderModule": ([c_uint64, c_uint64, c_void_p], None),
        "vkCreatePipelineCache": ([c_uint64, ctypes.POINTER(VkPipelineCacheCreateInfo), c_void_p, ctypes.POINTER(c_uint64)], c_int32),
        "vkDestroyPipelineCache": ([c_uint64, c_uint64, c_void_p], None),
        "vkGetPipelineCacheData": ([c_uint64, c_uint64, ctypes.POINTER(c_size_t), c_void_p], c_int32),
        "vkCreateComputePipelines": ([c_uint64, c_uint64, c_uint32, ctypes.POINTER(VkComputePipelineCreateInfo), c_void_p, ctypes.POINTER(c_uint64)], c_int32),
        "vkDestroyPipeline": ([c_uint64, c_uint64, c_void_p], None),
        "vkCreateDescriptorPool": ([c_uint64, ctypes.POINTER(VkDescriptorPoolCreateInfo), c_void_p, ctypes.POINTER(c_uint64)], c_int32),
        "vkDestroyDescriptorPool": ([c_uint64, c_uint64, c_void_p], None),
        "vkAllocateDescriptorSets": ([c_uint64, ctypes.POINTER(VkDescriptorSetAllocateInfo), ctypes.POINTER(c_uint64)], c_int32),
        "vkUpdateDescriptorSets": ([c_uint64, c_uint32, ctypes.POINTER(VkWriteDescriptorSet), c_uint32, c_void_p], None),
        "vkCreateCommandPool": ([c_uint64, ctypes.POINTER(VkCommandPoolCreateInfo), c_void_p, ctypes.POINTER(c_uint64)], c_int32),
        "vkDestroyCommandPool": ([c_uint64, c_uint64, c_void_p], None),
        "vkAllocateCommandBuffers": ([c_uint64, ctypes.POINTER(VkCommandBufferAllocateInfo), ctypes.POINTER(c_uint64)], c_int32),
        "vkBeginCommandBuffer": ([c_uint64, ctypes.POINTER(VkCommandBufferBeginInfo)], c_int32),
        "vkEndCommandBuffer": ([c_uint64], c_int32),
        "vkCmdBindPipeline": ([c_uint64, c_uint32, c_uint64], None),
        "vkCmdBindDescriptorSets": ([c_uint64, c_uint32, c_uint64, c_uint32, c_uint32, ctypes.POINTER(c_uint64), c_uint32, c_void_p], None),
        "vkCmdDispatch": ([c_uint64, c_uint32, c_uint32, c_uint32], None),
        "vkCreateFence": ([c_uint64, ctypes.POINTER(VkFenceCreateInfo), c_void_p, ctypes.POINTER(c_uint64)], c_int32),
        "vkDestroyFence": ([c_uint64, c_uint64, c_void_p], None),
        "vkQueueSubmit": ([c_uint64, c_uint32, ctypes.POINTER(VkSubmitInfo), c_uint64], c_int32),
        "vkWaitForFences": ([c_uint64, c_uint32, ctypes.POINTER(c_uint64), c_uint32, c_uint64], c_int32),
    }
    for name, (argtypes, restype) in sigs.items():
        fn = getattr(vk, name)
        fn.argtypes = argtypes
        fn.restype = restype


class VulkanComputeContext:
    """Minimal safe Vulkan 1.3 compute context over vulkan-1.dll."""

    def __init__(self) -> None:
        self.vk = ctypes.WinDLL("vulkan-1.dll")
        _bind_vk_functions(self.vk)
        self.instance = c_uint64(0)
        self.phys_dev = c_uint64(0)
        self.device = c_uint64(0)
        self.queue = c_uint64(0)
        self.queue_family = 0
        self.ext_names: set[str] = set()
        self.mem_props = VkPhysicalDeviceMemoryProperties()
        self.budget_props = VkPhysicalDeviceMemoryBudgetPropertiesEXT()

    def __enter__(self) -> "VulkanComputeContext":
        app = VkApplicationInfo(
            sType=VK_STRUCTURE_TYPE_APPLICATION_INFO,
            pNext=None,
            pApplicationName=b"scarlett-cleanroom-lab",
            applicationVersion=1,
            pEngineName=b"scarlett-lab",
            engineVersion=1,
            apiVersion=VK_API_VERSION_1_3,
        )
        ici = VkInstanceCreateInfo(
            sType=VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,
            pNext=None,
            flags=0,
            pApplicationInfo=pointer(app),
            enabledLayerCount=0,
            ppEnabledLayerNames=None,
            enabledExtensionCount=0,
            ppEnabledExtensionNames=None,
        )
        _check_vk(self.vk.vkCreateInstance(byref(ici), None, byref(self.instance)), "vkCreateInstance")

        cnt = c_uint32(0)
        _check_vk(self.vk.vkEnumeratePhysicalDevices(self.instance, byref(cnt), None), "vkEnumeratePhysicalDevices(count)")
        if cnt.value == 0:
            raise RuntimeError("No Vulkan physical devices detected")
        devs = (c_uint64 * cnt.value)()
        _check_vk(self.vk.vkEnumeratePhysicalDevices(self.instance, byref(cnt), devs), "vkEnumeratePhysicalDevices(list)")
        self.phys_dev = c_uint64(devs[0])

        ext_cnt = c_uint32(0)
        _check_vk(self.vk.vkEnumerateDeviceExtensionProperties(self.phys_dev, None, byref(ext_cnt), None), "vkEnumerateDeviceExtensionProperties(count)")
        exts = (VkExtensionProperties * ext_cnt.value)()
        _check_vk(self.vk.vkEnumerateDeviceExtensionProperties(self.phys_dev, None, byref(ext_cnt), exts), "vkEnumerateDeviceExtensionProperties(list)")
        self.ext_names = {e.extensionName.decode("utf-8", errors="ignore") for e in exts}

        # Query memory properties + VK_EXT_memory_budget
        self.budget_props.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MEMORY_BUDGET_PROPERTIES_EXT
        self.budget_props.pNext = None
        mem2 = VkPhysicalDeviceMemoryProperties2(
            sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MEMORY_PROPERTIES_2,
            pNext=c_void_p(ctypes.addressof(self.budget_props)) if "VK_EXT_memory_budget" in self.ext_names else None,
        )
        self.vk.vkGetPhysicalDeviceMemoryProperties2(self.phys_dev, byref(mem2))
        self.mem_props = mem2.memoryProperties

        # Pick compute queue family
        qf_cnt = c_uint32(0)
        self.vk.vkGetPhysicalDeviceQueueFamilyProperties(self.phys_dev, byref(qf_cnt), None)
        qfs = (VkQueueFamilyProperties * qf_cnt.value)()
        self.vk.vkGetPhysicalDeviceQueueFamilyProperties(self.phys_dev, byref(qf_cnt), qfs)
        for idx in range(qf_cnt.value):
            if qfs[idx].queueFlags & VK_QUEUE_COMPUTE_BIT:
                self.queue_family = idx
                break

        prio = c_float(1.0)
        dq = VkDeviceQueueCreateInfo(
            sType=VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
            pNext=None,
            flags=0,
            queueFamilyIndex=self.queue_family,
            queueCount=1,
            pQueuePriorities=pointer(prio),
        )
        dci = VkDeviceCreateInfo(
            sType=VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,
            pNext=None,
            flags=0,
            queueCreateInfoCount=1,
            pQueueCreateInfos=pointer(dq),
            enabledLayerCount=0,
            ppEnabledLayerNames=None,
            enabledExtensionCount=0,
            ppEnabledExtensionNames=None,
            pEnabledFeatures=None,
        )
        _check_vk(self.vk.vkCreateDevice(self.phys_dev, byref(dci), None, byref(self.device)), "vkCreateDevice")
        self.vk.vkGetDeviceQueue(self.device, self.queue_family, 0, byref(self.queue))
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self.device.value:
            self.vk.vkDestroyDevice(self.device, None)
            self.device = c_uint64(0)
        if self.instance.value:
            self.vk.vkDestroyInstance(self.instance, None)
            self.instance = c_uint64(0)

    def find_memory_type(self, type_bits: int, required_flags: int) -> int:
        for idx in range(self.mem_props.memoryTypeCount):
            if (type_bits & (1 << idx)) and (self.mem_props.memoryTypes[idx].propertyFlags & required_flags) == required_flags:
                return idx
        raise RuntimeError(f"No suitable Vulkan memory type for flags=0x{required_flags:x}")

    def run_spirv_compute(
        self,
        spirv_words: list[int],
        in_a: list[float],
        in_b: list[float],
        local_size_x: int = 32,
    ) -> dict[str, Any]:
        """Compile SPIR-V compute module, time cold/warm pipeline creation, and dispatch on live GPU."""
        if len(in_a) != len(in_b) or not in_a:
            raise ValueError("Input vectors must have equal non-zero length")
        n = len(in_a)
        byte_size = n * 4
        code_arr = (c_uint32 * len(spirv_words))(*spirv_words)

        sm_ci = VkShaderModuleCreateInfo(
            sType=VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO,
            pNext=None,
            flags=0,
            codeSize=len(spirv_words) * 4,
            pCode=code_arr,
        )
        shader_mod = c_uint64(0)
        t0 = time.perf_counter()
        _check_vk(self.vk.vkCreateShaderModule(self.device, byref(sm_ci), None, byref(shader_mod)), "vkCreateShaderModule")
        shader_mod_ms = (time.perf_counter() - t0) * 1000.0

        bindings = (VkDescriptorSetLayoutBinding * 3)(
            VkDescriptorSetLayoutBinding(0, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1, VK_SHADER_STAGE_COMPUTE_BIT, None),
            VkDescriptorSetLayoutBinding(1, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1, VK_SHADER_STAGE_COMPUTE_BIT, None),
            VkDescriptorSetLayoutBinding(2, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1, VK_SHADER_STAGE_COMPUTE_BIT, None),
        )
        dsl_ci = VkDescriptorSetLayoutCreateInfo(VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO, None, 0, 3, bindings)
        dsl = c_uint64(0)
        _check_vk(self.vk.vkCreateDescriptorSetLayout(self.device, byref(dsl_ci), None, byref(dsl)), "vkCreateDescriptorSetLayout")

        pl_ci = VkPipelineLayoutCreateInfo(VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO, None, 0, 1, pointer(dsl), 0, None)
        pipe_layout = c_uint64(0)
        _check_vk(self.vk.vkCreatePipelineLayout(self.device, byref(pl_ci), None, byref(pipe_layout)), "vkCreatePipelineLayout")

        pc_ci = VkPipelineCacheCreateInfo(VK_STRUCTURE_TYPE_PIPELINE_CACHE_CREATE_INFO, None, 0, 0, None)
        pipe_cache = c_uint64(0)
        _check_vk(self.vk.vkCreatePipelineCache(self.device, byref(pc_ci), None, byref(pipe_cache)), "vkCreatePipelineCache")

        stage = VkPipelineShaderStageCreateInfo(
            sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,
            pNext=None,
            flags=0,
            stage=VK_SHADER_STAGE_COMPUTE_BIT,
            module=shader_mod,
            pName=b"main",
            pSpecializationInfo=None,
        )
        cp_ci = VkComputePipelineCreateInfo(
            sType=VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO,
            pNext=None,
            flags=0,
            stage=stage,
            layout=pipe_layout,
            basePipelineHandle=0,
            basePipelineIndex=-1,
        )

        # Cold pipeline creation (populates VkPipelineCache)
        pipeline_cold = c_uint64(0)
        t1 = time.perf_counter()
        _check_vk(self.vk.vkCreateComputePipelines(self.device, pipe_cache, 1, byref(cp_ci), None, byref(pipeline_cold)), "vkCreateComputePipelines(cold)")
        cold_pipeline_ms = (time.perf_counter() - t1) * 1000.0

        # Query serialized cache size & test warm pipeline creation from cache
        cache_size = c_size_t(0)
        _check_vk(self.vk.vkGetPipelineCacheData(self.device, pipe_cache, byref(cache_size), None), "vkGetPipelineCacheData(size)")
        cache_blob = (ctypes.c_ubyte * cache_size.value)()
        _check_vk(self.vk.vkGetPipelineCacheData(self.device, pipe_cache, byref(cache_size), cache_blob), "vkGetPipelineCacheData(read)")

        warm_cache_ci = VkPipelineCacheCreateInfo(VK_STRUCTURE_TYPE_PIPELINE_CACHE_CREATE_INFO, None, 0, cache_size.value, c_void_p(ctypes.addressof(cache_blob)))
        warm_cache = c_uint64(0)
        _check_vk(self.vk.vkCreatePipelineCache(self.device, byref(warm_cache_ci), None, byref(warm_cache)), "vkCreatePipelineCache(warm)")
        pipeline_warm = c_uint64(0)
        t2 = time.perf_counter()
        _check_vk(self.vk.vkCreateComputePipelines(self.device, warm_cache, 1, byref(cp_ci), None, byref(pipeline_warm)), "vkCreateComputePipelines(warm)")
        warm_pipeline_ms = (time.perf_counter() - t2) * 1000.0

        # Allocate 3 storage buffers (A, B, Out) in HOST_VISIBLE | HOST_COHERENT memory
        buffers: list[c_uint64] = []
        memories: list[c_uint64] = []
        try:
            for idx, vec in enumerate((in_a, in_b, [0.0] * n)):
                bci = VkBufferCreateInfo(VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, None, 0, byte_size, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT, 0, 0, None)
                buf = c_uint64(0)
                _check_vk(self.vk.vkCreateBuffer(self.device, byref(bci), None, byref(buf)), f"vkCreateBuffer[{idx}]")
                buffers.append(buf)
                req = VkMemoryRequirements()
                self.vk.vkGetBufferMemoryRequirements(self.device, buf, byref(req))
                mem_type = self.find_memory_type(req.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT)
                mai = VkMemoryAllocateInfo(VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, None, req.size, mem_type)
                mem = c_uint64(0)
                _check_vk(self.vk.vkAllocateMemory(self.device, byref(mai), None, byref(mem)), f"vkAllocateMemory[{idx}]")
                memories.append(mem)
                _check_vk(self.vk.vkBindBufferMemory(self.device, buf, mem, 0), f"vkBindBufferMemory[{idx}]")
                ptr = c_void_p(0)
                _check_vk(self.vk.vkMapMemory(self.device, mem, 0, byte_size, 0, byref(ptr)), f"vkMapMemory[{idx}]")
                arr = (c_float * n).from_address(ptr.value)
                for j, val in enumerate(vec):
                    arr[j] = val
                self.vk.vkUnmapMemory(self.device, mem)

            pool_size = VkDescriptorPoolSize(VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 3)
            dp_ci = VkDescriptorPoolCreateInfo(VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO, None, 0, 1, 1, pointer(pool_size))
            desc_pool = c_uint64(0)
            _check_vk(self.vk.vkCreateDescriptorPool(self.device, byref(dp_ci), None, byref(desc_pool)), "vkCreateDescriptorPool")

            ds_ai = VkDescriptorSetAllocateInfo(VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO, None, desc_pool, 1, pointer(dsl))
            desc_set = c_uint64(0)
            _check_vk(self.vk.vkAllocateDescriptorSets(self.device, byref(ds_ai), byref(desc_set)), "vkAllocateDescriptorSets")

            buf_infos = (VkDescriptorBufferInfo * 3)(
                VkDescriptorBufferInfo(buffers[0], 0, VK_WHOLE_SIZE),
                VkDescriptorBufferInfo(buffers[1], 0, VK_WHOLE_SIZE),
                VkDescriptorBufferInfo(buffers[2], 0, VK_WHOLE_SIZE),
            )
            writes = (VkWriteDescriptorSet * 3)(
                VkWriteDescriptorSet(VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, None, desc_set, 0, 0, 1, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, None, pointer(buf_infos[0]), None),
                VkWriteDescriptorSet(VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, None, desc_set, 1, 0, 1, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, None, pointer(buf_infos[1]), None),
                VkWriteDescriptorSet(VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, None, desc_set, 2, 0, 1, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, None, pointer(buf_infos[2]), None),
            )
            self.vk.vkUpdateDescriptorSets(self.device, 3, writes, 0, None)

            cpool_ci = VkCommandPoolCreateInfo(VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO, None, VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT, self.queue_family)
            cmd_pool = c_uint64(0)
            _check_vk(self.vk.vkCreateCommandPool(self.device, byref(cpool_ci), None, byref(cmd_pool)), "vkCreateCommandPool")

            cb_ai = VkCommandBufferAllocateInfo(VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO, None, cmd_pool, VK_COMMAND_BUFFER_LEVEL_PRIMARY, 1)
            cmd_buf = c_uint64(0)
            _check_vk(self.vk.vkAllocateCommandBuffers(self.device, byref(cb_ai), byref(cmd_buf)), "vkAllocateCommandBuffers")

            cbi = VkCommandBufferBeginInfo(VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO, None, VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT, None)
            _check_vk(self.vk.vkBeginCommandBuffer(cmd_buf, byref(cbi)), "vkBeginCommandBuffer")
            self.vk.vkCmdBindPipeline(cmd_buf, VK_PIPELINE_BIND_POINT_COMPUTE, pipeline_warm)
            self.vk.vkCmdBindDescriptorSets(cmd_buf, VK_PIPELINE_BIND_POINT_COMPUTE, pipe_layout, 0, 1, byref(desc_set), 0, None)
            groups_x = (n + local_size_x - 1) // local_size_x
            self.vk.vkCmdDispatch(cmd_buf, groups_x, 1, 1)
            _check_vk(self.vk.vkEndCommandBuffer(cmd_buf), "vkEndCommandBuffer")

            fence = c_uint64(0)
            fci = VkFenceCreateInfo(VK_STRUCTURE_TYPE_FENCE_CREATE_INFO, None, 0)
            _check_vk(self.vk.vkCreateFence(self.device, byref(fci), None, byref(fence)), "vkCreateFence")

            submit = VkSubmitInfo(VK_STRUCTURE_TYPE_SUBMIT_INFO, None, 0, None, None, 1, pointer(cmd_buf), 0, None)
            t3 = time.perf_counter()
            _check_vk(self.vk.vkQueueSubmit(self.queue, 1, byref(submit), fence), "vkQueueSubmit")
            _check_vk(self.vk.vkWaitForFences(self.device, 1, byref(fence), 1, 5_000_000_000), "vkWaitForFences")
            dispatch_wait_ms = (time.perf_counter() - t3) * 1000.0

            ptr_out = c_void_p(0)
            _check_vk(self.vk.vkMapMemory(self.device, memories[2], 0, byte_size, 0, byref(ptr_out)), "vkMapMemory(out)")
            out_vals = [float((c_float * n).from_address(ptr_out.value)[i]) for i in range(n)]
            self.vk.vkUnmapMemory(self.device, memories[2])

            self.vk.vkDestroyFence(self.device, fence, None)
            self.vk.vkDestroyCommandPool(self.device, cmd_pool, None)
            self.vk.vkDestroyDescriptorPool(self.device, desc_pool, None)

            return {
                "element_count": n,
                "local_size_x": local_size_x,
                "spirv_bytes": len(spirv_words) * 4,
                "shader_module_ms": round(shader_mod_ms, 4),
                "cold_pipeline_ms": round(cold_pipeline_ms, 4),
                "warm_pipeline_ms": round(warm_pipeline_ms, 4),
                "pipeline_cache_bytes": cache_size.value,
                "gpu_dispatch_wait_ms": round(dispatch_wait_ms, 4),
                "output": out_vals,
            }
        finally:
            for b in buffers:
                self.vk.vkDestroyBuffer(self.device, b, None)
            for m in memories:
                self.vk.vkFreeMemory(self.device, m, None)
            self.vk.vkDestroyPipeline(self.device, pipeline_warm, None)
            self.vk.vkDestroyPipeline(self.device, pipeline_cold, None)
            self.vk.vkDestroyPipelineCache(self.device, warm_cache, None)
            self.vk.vkDestroyPipelineCache(self.device, pipe_cache, None)
            self.vk.vkDestroyPipelineLayout(self.device, pipe_layout, None)
            self.vk.vkDestroyDescriptorSetLayout(self.device, dsl, None)
            self.vk.vkDestroyShaderModule(self.device, shader_mod, None)


def collect_gpu_telemetry() -> GpuTelemetry:
    """Collect live GPU, Vulkan 1.x extension, heap/BAR, and subgroup telemetry."""
    nv_name = nv_driver = None
    nv_vram = pcie_gen = pcie_width = None
    try:
        smi = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,driver_version,pcie.link.gen.current,pcie.link.width.current",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if smi.returncode == 0 and smi.stdout.strip():
            parts = [p.strip() for p in smi.stdout.strip().splitlines()[0].split(",")]
            if len(parts) >= 5:
                nv_name = parts[0]
                nv_vram = int(parts[1])
                nv_driver = parts[2]
                pcie_gen = int(parts[3])
                pcie_width = int(parts[4])
    except OSError:
        pass

    loader_warnings: list[str] = []
    subgroup_size = min_subgroup = max_subgroup = None
    try:
        vi = subprocess.run(["vulkaninfo"], capture_output=True, text=True, timeout=15, check=False)
        for line in (vi.stderr + "\n" + vi.stdout).splitlines():
            if line.startswith(("ERROR:", "WARNING:")):
                loader_warnings.append(line.strip())
            if subgroup_size is None:
                m = re.search(r"^\s*subgroupSize\s*=\s*(\d+)", line)
                if m:
                    subgroup_size = int(m.group(1))
            if min_subgroup is None:
                m = re.search(r"^\s*minSubgroupSize\s*=\s*(\d+)", line)
                if m:
                    min_subgroup = int(m.group(1))
            if max_subgroup is None:
                m = re.search(r"^\s*maxSubgroupSize\s*=\s*(\d+)", line)
                if m:
                    max_subgroup = int(m.group(1))
    except OSError:
        pass

    with VulkanComputeContext() as ctx:
        props = VkPhysicalDeviceProperties()
        ctx.vk.vkGetPhysicalDeviceProperties(ctx.phys_dev, byref(props))

        device_local_bytes = 0
        bar_bytes = 0
        budget_bytes = None
        usage_bytes = None

        host_visible_heaps: set[int] = set()
        for t_idx in range(ctx.mem_props.memoryTypeCount):
            mt = ctx.mem_props.memoryTypes[t_idx]
            if (mt.propertyFlags & (VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT | VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT)) == (
                VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT | VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT
            ):
                host_visible_heaps.add(mt.heapIndex)

        for h_idx in range(ctx.mem_props.memoryHeapCount):
            heap = ctx.mem_props.memoryHeaps[h_idx]
            if heap.flags & 0x1:  # VK_MEMORY_HEAP_DEVICE_LOCAL_BIT
                if h_idx in host_visible_heaps and heap.size <= 512 * 1024 * 1024:
                    bar_bytes = max(bar_bytes, int(heap.size))
                else:
                    device_local_bytes = max(device_local_bytes, int(heap.size))
                if "VK_EXT_memory_budget" in ctx.ext_names and h_idx not in host_visible_heaps:
                    budget_bytes = int(ctx.budget_props.heapBudget[h_idx])
                    usage_bytes = int(ctx.budget_props.heapUsage[h_idx])

        if bar_bytes == 0 and host_visible_heaps:
            for h_idx in host_visible_heaps:
                bar_bytes = max(bar_bytes, int(ctx.mem_props.memoryHeaps[h_idx].size))

        rebar_enabled = bar_bytes > 512 * 1024 * 1024
        ext_map = {ext: (ext in ctx.ext_names) for ext in CRITICAL_60FPS_EXTENSIONS}

        findings: list[str] = []
        if device_local_bytes <= 8 * 1024**3:
            findings.append(
                f"8GB-class VRAM ceiling detected ({device_local_bytes / 1024**3:.2f} GiB); strict LRU VRAM residency cap (<=85%) is mandatory to avoid 56%-100% OOM."
            )
        if not rebar_enabled:
            findings.append(
                f"Resizable BAR is capped/disabled (HOST_VISIBLE|DEVICE_LOCAL BAR heap is only {bar_bytes / 1024**2:.1f} MiB); requires explicit staging ring-buffer."
            )
        if min_subgroup == 32 and max_subgroup == 32:
            findings.append(
                "Hardware subgroup width is locked to 32 (Wave32); RDNA2 Wave64 shaders must be lowered to Wave32 to avoid NVIDIA slow-paths."
            )
        if pcie_gen is not None and pcie_width is not None and pcie_gen <= 3 and pcie_width <= 8:
            findings.append(
                f"PCIe link is Gen{pcie_gen} x{pcie_width}; minimizes tolerance for PCIe VRAM thrashing."
            )
        if loader_warnings:
            findings.append(f"Detected {len(loader_warnings)} Vulkan loader warning(s)/error(s) (stale overlay/hook manifests).")

        return GpuTelemetry(
            device_name=props.deviceName.decode("utf-8", errors="ignore"),
            vendor_id=f"0x{props.vendorID:04x}",
            device_id=f"0x{props.deviceID:04x}",
            vulkan_api_version=_decode_vk_version(props.apiVersion),
            driver_version_raw=int(props.driverVersion),
            nvidia_smi_name=nv_name,
            nvidia_vram_mib=nv_vram,
            nvidia_driver=nv_driver,
            pcie_gen=pcie_gen,
            pcie_width=pcie_width,
            device_local_heap_bytes=device_local_bytes,
            bar_device_host_visible_bytes=bar_bytes,
            rebar_enabled=rebar_enabled,
            live_vram_budget_bytes=budget_bytes,
            live_vram_usage_bytes=usage_bytes,
            subgroup_size=subgroup_size,
            min_subgroup_size=min_subgroup,
            max_subgroup_size=max_subgroup,
            supported_60fps_extensions=ext_map,
            loader_warnings=loader_warnings,
            findings=findings,
        )


def telemetry_to_dict(t: GpuTelemetry) -> dict[str, Any]:
    return asdict(t)
